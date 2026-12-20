"""Command queue and online status for real devices.

Real devices upload readings through /api/v1/readings and poll this queue for
remote watering or stop commands.  The server never trusts itself to run the
pump: the device decides whether a command may run (water level, cooldown,
sensor faults, time limit) and reports the outcome.  Virtual ``demo-`` devices
keep using /api/v1/simulation.
"""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

DeviceId = Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')]
ONLINE_SECONDS = 35        # device uploads every 10 s; allow a few retries
DEFAULT_TTL_SECONDS = 60
ACTIVE = ('queued', 'delivered')


def stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds')


class CommandInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    command_id: UUID
    action: Literal['water', 'stop']
    ttl_seconds: int = Field(default=DEFAULT_TTL_SECONDS, ge=5, le=300, strict=True)


class ResultInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: Literal['done', 'rejected']
    reason: str | None = Field(default=None, max_length=80)
    pump_seconds: float | None = Field(default=None, ge=0, le=60, allow_inf_nan=False)


class DeviceCommand(BaseModel):
    command_id: UUID
    device_id: str
    action: Literal['water', 'stop']
    status: Literal['queued', 'delivered', 'done', 'rejected', 'expired', 'cancelled']
    created_at: datetime
    expires_at: datetime
    delivered_at: datetime | None = None
    finished_at: datetime | None = None
    reason: str | None = None
    pump_seconds: float | None = None


class DeviceStatus(BaseModel):
    device_id: str
    online: bool
    online_threshold_seconds: int
    last_received_at: datetime
    seconds_since_last: float
    soil_moisture: float
    water_level: Literal['ok', 'low']
    pump_running: bool
    pending_command: DeviceCommand | None
    can_water: bool
    blocked_reason: str | None


class DeviceCommands:
    def __init__(self, connect, clock=None):
        self.connect = connect
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # ----- helpers -----
    @staticmethod
    def _row(row) -> DeviceCommand:
        return DeviceCommand(**dict(row))

    def _expire(self, conn, device_id: str, now: datetime) -> None:
        conn.execute(
            '''UPDATE device_commands SET status='expired', finished_at=?, reason='命令逾期，裝置未處理'
               WHERE device_id=? AND status IN ('queued','delivered') AND expires_at<=?''',
            (stamp(now), device_id, stamp(now)))

    def _latest(self, conn, device_id: str):
        return conn.execute(
            '''SELECT * FROM readings WHERE device_id=? ORDER BY measured_at DESC, id DESC LIMIT 1''',
            (device_id,)).fetchone()

    def _last_received(self, conn, device_id: str):
        value = conn.execute('SELECT MAX(received_at) FROM readings WHERE device_id=?', (device_id,)).fetchone()[0]
        return datetime.fromisoformat(value) if value else None

    def _check_real_device(self, conn, device_id: str):
        if device_id.startswith('demo-'):
            raise HTTPException(409, 'demo- 裝置是模擬裝置，請改用 /api/v1/simulation')
        last = self._last_received(conn, device_id)
        if last is None:
            raise HTTPException(404, '找不到此裝置，尚無任何量測資料')
        return last

    def _water_block(self, conn, device_id: str, now: datetime) -> str | None:
        last = self._last_received(conn, device_id)
        if last is None:
            return '尚無量測資料'
        if (now - last).total_seconds() > ONLINE_SECONDS:
            return '裝置離線'
        latest = self._latest(conn, device_id)
        if latest['water_level'] == 'low':
            return '水箱缺水'
        if latest['pump_running']:
            return '水泵正在運轉'
        if conn.execute(
                '''SELECT 1 FROM device_commands WHERE device_id=? AND action='water'
                   AND status IN ('queued','delivered') AND expires_at>?''',
                (device_id, stamp(now))).fetchone():
            return '已有澆水命令等待裝置處理'
        return None

    # ----- routes -----
    def router(self) -> APIRouter:
        router = APIRouter(prefix='/api/v1/devices', tags=['device commands'])

        @router.post('/{device_id}/commands', response_model=DeviceCommand)
        def create(device_id: DeviceId, payload: CommandInput):
            now = self.clock()
            with closing(self.connect()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                self._check_real_device(conn, device_id)
                old = conn.execute('SELECT * FROM device_commands WHERE device_id=? AND command_id=?',
                                   (device_id, str(payload.command_id))).fetchone()
                if old:
                    if old['action'] != payload.action:
                        raise HTTPException(409, '同一 command_id 不可用於不同命令')
                    return self._row(old)
                self._expire(conn, device_id, now)
                if payload.action == 'water':
                    blocked = self._water_block(conn, device_id, now)
                    if blocked:
                        raise HTTPException(409, blocked)
                else:
                    conn.execute(
                        '''UPDATE device_commands SET status='cancelled', finished_at=?, reason='已被停止命令取代'
                           WHERE device_id=? AND action='water' AND status='queued' ''',
                        (stamp(now), device_id))
                conn.execute(
                    '''INSERT INTO device_commands (command_id, device_id, action, status, created_at, expires_at)
                       VALUES (?,?,?,?,?,?)''',
                    (str(payload.command_id), device_id, payload.action, 'queued', stamp(now),
                     stamp(now + timedelta(seconds=payload.ttl_seconds))))
                row = conn.execute('SELECT * FROM device_commands WHERE device_id=? AND command_id=?',
                                   (device_id, str(payload.command_id))).fetchone()
            return self._row(row)

        @router.get('/{device_id}/commands/pending', response_model=list[DeviceCommand])
        def pending(device_id: DeviceId):
            now = self.clock()
            with closing(self.connect()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                self._check_real_device(conn, device_id)
                self._expire(conn, device_id, now)
                conn.execute(
                    '''UPDATE device_commands SET status='delivered', delivered_at=?
                       WHERE device_id=? AND status='queued' ''', (stamp(now), device_id))
                rows = conn.execute(
                    '''SELECT * FROM device_commands WHERE device_id=? AND status IN ('queued','delivered')
                       ORDER BY created_at, rowid''', (device_id,)).fetchall()
            return [self._row(r) for r in rows]

        @router.post('/{device_id}/commands/{command_id}/result', response_model=DeviceCommand)
        def result(device_id: DeviceId, command_id: UUID, payload: ResultInput):
            now = self.clock()
            with closing(self.connect()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                self._check_real_device(conn, device_id)
                row = conn.execute('SELECT * FROM device_commands WHERE device_id=? AND command_id=?',
                                   (device_id, str(command_id))).fetchone()
                if row is None:
                    raise HTTPException(404, '找不到此命令')
                if row['status'] not in ACTIVE:
                    if row['status'] == payload.status:
                        return self._row(row)          # retried report
                    raise HTTPException(409, f"命令已結束（{row['status']}），不可改為 {payload.status}")
                # A report that arrives after expires_at is still accepted: it states what the pump did.
                conn.execute(
                    '''UPDATE device_commands SET status=?, finished_at=?, reason=?, pump_seconds=?,
                       delivered_at=COALESCE(delivered_at, ?) WHERE device_id=? AND command_id=?''',
                    (payload.status, stamp(now), payload.reason, payload.pump_seconds, stamp(now),
                     device_id, str(command_id)))
                row = conn.execute('SELECT * FROM device_commands WHERE device_id=? AND command_id=?',
                                   (device_id, str(command_id))).fetchone()
            return self._row(row)

        @router.get('/{device_id}/commands', response_model=list[DeviceCommand])
        def history(device_id: DeviceId, limit: Annotated[int, Query(ge=1, le=100)] = 20):
            now = self.clock()
            with closing(self.connect()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                self._check_real_device(conn, device_id)
                self._expire(conn, device_id, now)
                rows = conn.execute(
                    'SELECT * FROM device_commands WHERE device_id=? ORDER BY created_at DESC, rowid DESC LIMIT ?',
                    (device_id, limit)).fetchall()
            return [self._row(r) for r in rows]

        @router.get('/{device_id}/status', response_model=DeviceStatus)
        def status(device_id: DeviceId):
            now = self.clock()
            with closing(self.connect()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                last = self._check_real_device(conn, device_id)
                self._expire(conn, device_id, now)
                latest = self._latest(conn, device_id)
                active = conn.execute(
                    '''SELECT * FROM device_commands WHERE device_id=? AND status IN ('queued','delivered')
                       ORDER BY created_at DESC, rowid DESC LIMIT 1''', (device_id,)).fetchone()
                blocked = self._water_block(conn, device_id, now)
            age = (now - last).total_seconds()
            return DeviceStatus(
                device_id=device_id, online=age <= ONLINE_SECONDS, online_threshold_seconds=ONLINE_SECONDS,
                last_received_at=last, seconds_since_last=round(age, 1),
                soil_moisture=latest['soil_moisture'], water_level=latest['water_level'],
                pump_running=bool(latest['pump_running']),
                pending_command=self._row(active) if active else None,
                can_water=blocked is None, blocked_reason=blocked)

        return router
