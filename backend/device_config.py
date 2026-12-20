"""Per-device configuration, firmware sync and drying forecast for real devices.

The configuration is what the *server* asks the device to use.  The firmware
still clamps every value to its own hard limits, so a wrong configuration can
never make the pump run longer than the firmware's compiled-in maximum.
Species thresholds are the demonstration bands used by the simulator; they are
not calibrated for real soil and can be overridden with ``dry_pct``.
"""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
import json

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.catalog import BY_ID
from backend.device_commands import ACTIVE, DeviceCommands, stamp
from backend.simulation import DEMO_BANDS

DeviceId = Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')]
DEFAULT_DRY_PCT = 30.0


class ConfigInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    species_id: str | None = Field(default=None, max_length=64)
    auto_enabled: bool = Field(default=False, strict=True)
    dry_pct: float | None = Field(default=None, ge=5, le=80, allow_inf_nan=False)
    dry_samples: int = Field(default=3, ge=2, le=6, strict=True)
    pump_seconds: int = Field(default=3, ge=1, le=5, strict=True)
    cooldown_seconds: int = Field(default=60, ge=30, le=600, strict=True)
    raw_dry: int = Field(default=0, ge=0, le=1023, strict=True)
    raw_wet: int = Field(default=700, ge=0, le=1023, strict=True)

    @model_validator(mode='after')
    def check(self):
        if self.raw_wet < self.raw_dry + 100:
            raise ValueError('raw_wet 必須比 raw_dry 至少大 100')
        if self.species_id is not None and self.species_id not in BY_ID:
            raise ValueError('未知的植物 species_id')
        return self


class DeviceConfig(ConfigInput):
    device_id: str
    version: int
    effective_dry_pct: float
    threshold_source: Literal['custom', 'species_demo', 'default']
    updated_at: datetime | None


class Forecast(BaseModel):
    device_id: str
    threshold_pct: float
    current_pct: float | None
    drying_rate_pct_per_hour: float | None
    hours_until_threshold: float | None
    samples_used: int
    note: str


def effective_threshold(cfg: ConfigInput) -> tuple[float, str]:
    if cfg.dry_pct is not None:
        return cfg.dry_pct, 'custom'
    if cfg.species_id in DEMO_BANDS:
        return float(DEMO_BANDS[cfg.species_id][0]), 'species_demo'
    return DEFAULT_DRY_PCT, 'default'


def fit_drying(points: list[tuple[float, float]]) -> float | None:
    """Least-squares slope in %/hour for (hours, moisture) points; None if unusable."""
    n = len(points)
    if n < 6:
        return None
    mean_t = sum(t for t, _ in points) / n
    mean_m = sum(m for _, m in points) / n
    var = sum((t - mean_t) ** 2 for t, _ in points)
    if var < (0.05 ** 2):          # less than ~3 minutes of spread
        return None
    return sum((t - mean_t) * (m - mean_m) for t, m in points) / var


class DeviceConfigs:
    def __init__(self, connect, commands: DeviceCommands, clock=None):
        self.connect = connect
        self.commands = commands
        self.clock = clock or (lambda: self.commands.clock())

    def _load(self, conn, device_id: str) -> DeviceConfig:
        row = conn.execute('SELECT * FROM device_config WHERE device_id=?', (device_id,)).fetchone()
        data = json.loads(row['config_json']) if row else {}
        cfg = ConfigInput(**data)
        dry, source = effective_threshold(cfg)
        return DeviceConfig(**cfg.model_dump(), device_id=device_id,
                            version=row['version'] if row else 0,
                            effective_dry_pct=dry, threshold_source=source,
                            updated_at=row['updated_at'] if row else None)

    @staticmethod
    def _reject_demo(device_id: str):
        if device_id.startswith('demo-'):
            raise HTTPException(409, 'demo- 裝置是模擬裝置，請改用 /api/v1/simulation')

    def router(self) -> APIRouter:
        router = APIRouter(prefix='/api/v1/devices', tags=['device config'])

        @router.get('/{device_id}/config', response_model=DeviceConfig)
        def get_config(device_id: DeviceId):
            self._reject_demo(device_id)
            with closing(self.connect()) as conn:
                return self._load(conn, device_id)

        @router.put('/{device_id}/config', response_model=DeviceConfig)
        def put_config(device_id: DeviceId, payload: ConfigInput):
            self._reject_demo(device_id)
            now = stamp(self.clock())
            with closing(self.connect()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                old = conn.execute('SELECT version, config_json FROM device_config WHERE device_id=?',
                                   (device_id,)).fetchone()
                body = json.dumps(payload.model_dump(), sort_keys=True)
                if old and old['config_json'] == body:
                    return self._load(conn, device_id)            # unchanged: keep version stable
                version = (old['version'] if old else 0) + 1
                conn.execute(
                    '''INSERT INTO device_config (device_id, config_json, version, updated_at) VALUES (?,?,?,?)
                       ON CONFLICT(device_id) DO UPDATE SET config_json=excluded.config_json,
                       version=excluded.version, updated_at=excluded.updated_at''',
                    (device_id, body, version, now))
                return self._load(conn, device_id)

        @router.get('/{device_id}/sync')
        def sync(device_id: DeviceId):
            """Flat JSON for the microcontroller: config plus at most one command."""
            self._reject_demo(device_id)
            now = self.clock()
            with closing(self.connect()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                self.commands._expire(conn, device_id, now)
                conn.execute('''UPDATE device_commands SET status='delivered', delivered_at=?
                                WHERE device_id=? AND status='queued' ''', (stamp(now), device_id))
                cmd = conn.execute(
                    '''SELECT * FROM device_commands WHERE device_id=? AND status IN ('queued','delivered')
                       ORDER BY CASE action WHEN 'stop' THEN 0 ELSE 1 END, created_at, rowid LIMIT 1''',
                    (device_id,)).fetchone()
                cfg = self._load(conn, device_id)
            return {
                'cfg_ver': cfg.version, 'auto': int(cfg.auto_enabled),
                'dry_pct': cfg.effective_dry_pct, 'samples': cfg.dry_samples,
                'pump_s': cfg.pump_seconds, 'cool_s': cfg.cooldown_seconds,
                'raw_dry': cfg.raw_dry, 'raw_wet': cfg.raw_wet,
                'cmd_id': cmd['command_id'] if cmd else '',
                'cmd': cmd['action'] if cmd else 'none',
            }

        @router.get('/{device_id}/forecast', response_model=Forecast)
        def forecast(device_id: DeviceId, window_hours: Annotated[float, Query(ge=0.25, le=48)] = 6):
            self._reject_demo(device_id)
            now = self.clock()
            since = stamp(now - timedelta(hours=window_hours))
            with closing(self.connect()) as conn:
                cfg = self._load(conn, device_id)
                rows = conn.execute(
                    '''SELECT soil_moisture, pump_running, measured_at FROM readings
                       WHERE device_id=? AND measured_at>=? ORDER BY measured_at, id''',
                    (device_id, since)).fetchall()
            if not rows:
                raise HTTPException(404, '找不到此裝置，視窗內沒有量測資料')
            series = [(datetime.fromisoformat(r['measured_at']), r['soil_moisture'], bool(r['pump_running']))
                      for r in rows]
            # keep only the data after the most recent watering (a jump of >= 3 points or pump running)
            start = 0
            for i in range(1, len(series)):
                if series[i][2] or series[i][1] - series[i - 1][1] >= 3:
                    start = i + 1
            segment = series[start:]
            t0 = segment[0][0] if segment else None
            points = [((t - t0).total_seconds() / 3600, m) for t, m, _ in segment] if t0 else []
            slope = fit_drying(points)
            threshold = cfg.effective_dry_pct
            current = series[-1][1]
            if slope is None:
                return Forecast(device_id=device_id, threshold_pct=threshold, current_pct=current,
                                drying_rate_pct_per_hour=None, hours_until_threshold=None,
                                samples_used=len(points), note='資料不足：澆水後至少需要約 1 分鐘、6 筆連續資料')
            if slope >= -0.05:
                return Forecast(device_id=device_id, threshold_pct=threshold, current_pct=current,
                                drying_rate_pct_per_hour=round(slope, 3), hours_until_threshold=None,
                                samples_used=len(points), note='濕度沒有明顯下降，無法預測')
            hours = max(0.0, (current - threshold) / -slope)
            return Forecast(device_id=device_id, threshold_pct=threshold, current_pct=current,
                            drying_rate_pct_per_hour=round(slope, 3), hours_until_threshold=round(hours, 2),
                            samples_used=len(points), note='線性估計，僅供參考；實際速度受溫度、光照與盆器影響')

        return router
