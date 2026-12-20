"""Telemetry, care advice and isolated virtual watering controls."""

from contextlib import asynccontextmanager, closing
import asyncio
import logging
import secrets
from datetime import datetime, timedelta, timezone
import os
import json
from pathlib import Path
import sqlite3
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from backend.catalog import BY_ID, CATALOG, Species
from backend.cultivation import Advice, AdviceInput, Cultivation, CultivationInput, advise
from backend.device_commands import DeviceCommands
from backend.device_config import DeviceConfigs
from backend.simulation import Simulation

BASE_DIR = Path(__file__).resolve().parent
DeviceId = Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')]


def utc_string(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds')


class ReadingInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    device_id: DeviceId
    sample_id: UUID
    soil_moisture: float = Field(ge=0, le=100, strict=True, allow_inf_nan=False)
    water_level: Literal['ok', 'low']
    pump_running: bool = Field(strict=True)
    source: Literal['simulated', 'device']
    measured_at: AwareDatetime

    @field_validator('measured_at')
    @classmethod
    def valid_time(cls, value: datetime) -> datetime:
        if value > datetime.now(timezone.utc) + timedelta(minutes=5):
            raise ValueError('measured_at must not be more than 5 minutes in the future')
        return value.astimezone(timezone.utc)


class Reading(ReadingInput):
    id: int
    received_at: AwareDatetime


class IngestResult(BaseModel):
    duplicate: bool
    reading: Reading


class ReadingPage(BaseModel):
    items: list[Reading]
    limit: int
    offset: int


class DeviceSummary(BaseModel):
    device_id: str
    last_received_at: AwareDatetime
    reading_count: int


def create_app(db_path: str | Path | None = None, *, run_simulation: bool = True) -> FastAPI:
    database = Path(db_path or os.getenv('PLANT_DB_PATH', str(BASE_DIR / 'data' / 'plant.db')))

    def connect() -> sqlite3.Connection:
        conn = sqlite3.connect(database, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    simulation = Simulation(connect)
    access_token = os.getenv('PLANT_ACCESS_TOKEN', '')
    if access_token and len(access_token) < 24:
        raise ValueError('PLANT_ACCESS_TOKEN must contain at least 24 characters')

    async def simulate():
        while True:
            await asyncio.sleep(1)
            try:
                await asyncio.to_thread(simulation.tick, datetime.now(timezone.utc).timestamp())
            except Exception:
                logging.getLogger(__name__).exception('Simulation update failed')

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database.parent.mkdir(parents=True, exist_ok=True)
        with closing(connect()) as conn:
            conn.executescript((BASE_DIR / 'schema.sql').read_text(encoding='utf-8'))
            conn.commit()
        simulation.initialize(datetime.now(timezone.utc).timestamp())
        task = asyncio.create_task(simulate()) if run_simulation else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    app = FastAPI(
        title='Adaptive Plant Watering API', version='0.5.0', lifespan=lifespan,
        description='植物圖鑑、照護建議、模擬澆水，以及真實裝置的命令佇列與在線狀態。',
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'],
        allow_methods=['GET', 'POST', 'PUT'], allow_headers=['Content-Type', 'Authorization'],
    )

    @app.middleware('http')
    async def access_control(request, call_next):
        if request.url.path.startswith('/api/') or request.url.path == '/health':
            if request.method != 'OPTIONS':
                if access_token:
                    supplied = request.headers.get('authorization', '')
                    if not secrets.compare_digest(supplied.encode(), ('Bearer ' + access_token).encode()):
                        return JSONResponse({'detail': '請輸入正確的遠端存取金鑰'}, status_code=401)
                elif request.client and request.client.host not in ('127.0.0.1', '::1', 'testclient'):
                    return JSONResponse({'detail': '遠端存取需先在伺服器設定 PLANT_ACCESS_TOKEN'}, status_code=403)
        return await call_next(request)

    app.state.simulation = simulation
    app.include_router(simulation.router())
    device_commands = DeviceCommands(connect)
    app.state.device_commands = device_commands
    app.include_router(device_commands.router())
    device_configs = DeviceConfigs(connect, device_commands)
    app.state.device_configs = device_configs
    app.include_router(device_configs.router())

    def as_reading(row: sqlite3.Row) -> Reading:
        data = dict(row)
        data['pump_running'] = bool(data['pump_running'])
        return Reading(**data)

    @app.get('/health')
    def health() -> dict[str, str]:
        with closing(connect()) as conn:
            conn.execute('SELECT COUNT(*) FROM readings').fetchone()
        return {'status': 'ok', 'database': 'ok'}

    @app.post('/api/v1/readings', response_model=IngestResult)
    def ingest(payload: ReadingInput) -> IngestResult:
        if payload.device_id.startswith('demo-'):
            raise HTTPException(409, 'demo- 前綴保留給伺服器模擬器，請改用其他裝置名稱')
        values = (
            payload.device_id, str(payload.sample_id), payload.soil_moisture,
            payload.water_level, int(payload.pump_running), payload.source,
            utc_string(payload.measured_at), utc_string(datetime.now(timezone.utc)),
        )
        with closing(connect()) as conn, conn:
            # The unique constraint also handles simultaneous retries safely.
            cursor = conn.execute(
                '''INSERT INTO readings
                   (device_id, sample_id, soil_moisture, water_level, pump_running,
                    source, measured_at, received_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(device_id, sample_id) DO NOTHING''', values,
            )
            duplicate = cursor.rowcount == 0
            row = conn.execute(
                'SELECT * FROM readings WHERE device_id = ? AND sample_id = ?', values[:2],
            ).fetchone()
            reading = as_reading(row)
            if duplicate and any(
                getattr(reading, field) != getattr(payload, field)
                for field in ReadingInput.model_fields
            ):
                raise HTTPException(409, 'sample_id already exists with different data')
        return IngestResult(duplicate=duplicate, reading=reading)

    @app.get('/api/v1/devices', response_model=list[DeviceSummary])
    def devices():
        with closing(connect()) as conn:
            rows = conn.execute(
                '''SELECT device_id, MAX(received_at) AS last_received_at,
                   COUNT(*) AS reading_count FROM readings GROUP BY device_id ORDER BY device_id'''
            ).fetchall()
        return [dict(row) for row in rows]

    @app.get('/api/v1/devices/{device_id}/readings/latest', response_model=Reading)
    def latest(device_id: DeviceId):
        with closing(connect()) as conn:
            row = conn.execute(
                '''SELECT * FROM readings WHERE device_id = ?
                   ORDER BY measured_at DESC, id DESC LIMIT 1''', (device_id,),
            ).fetchone()
        if row is None:
            raise HTTPException(404, 'No readings for this device')
        return as_reading(row)

    @app.get('/api/v1/devices/{device_id}/readings', response_model=ReadingPage)
    def history(
        device_id: DeviceId,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        with closing(connect()) as conn:
            rows = conn.execute(
                '''SELECT * FROM readings WHERE device_id = ?
                   ORDER BY measured_at DESC, id DESC LIMIT ? OFFSET ?''',
                (device_id, limit, offset),
            ).fetchall()
        return ReadingPage(items=[as_reading(row) for row in rows], limit=limit, offset=offset)

    def species_or_404(species_id: str) -> Species:
        if species_id not in BY_ID:
            raise HTTPException(404, 'Unknown species_id')
        return BY_ID[species_id]

    @app.get('/api/v1/plant-catalog', response_model=list[Species], tags=['plant catalog'])
    def catalog(q: Annotated[str, Query(max_length=100)] = '',
                watering_need: Literal['low', 'moderate'] | None = None):
        query = q.strip().casefold()
        return [p for p in CATALOG
                if (watering_need is None or p.watering_need == watering_need)
                and query in ' '.join([p.name, p.scientific_name, *p.aliases]).casefold()]

    @app.get('/api/v1/plant-catalog/{species_id}', response_model=Species, tags=['plant catalog'])
    def species_detail(species_id: str):
        return species_or_404(species_id)

    @app.post('/api/v1/plant-catalog/{species_id}/advice', response_model=Advice, tags=['plant catalog'])
    def species_advice(species_id: str, payload: AdviceInput):
        return advise(species_or_404(species_id), payload)

    @app.put('/api/v1/devices/{device_id}/cultivation', response_model=Cultivation, tags=['cultivation'])
    def save_cultivation(device_id: DeviceId, payload: CultivationInput):
        species_or_404(payload.species_id)
        updated = utc_string(datetime.now(timezone.utc))
        with closing(connect()) as conn, conn:
            conn.execute('''INSERT INTO cultivation_profiles VALUES (?, ?, ?)
                ON CONFLICT(device_id) DO UPDATE SET
                profile_json=excluded.profile_json, updated_at=excluded.updated_at''',
                (device_id, payload.model_dump_json(), updated))
        return Cultivation(**payload.model_dump(), device_id=device_id, updated_at=updated)

    @app.get('/api/v1/devices/{device_id}/cultivation', response_model=Cultivation, tags=['cultivation'])
    def get_cultivation(device_id: DeviceId):
        with closing(connect()) as conn:
            row = conn.execute('SELECT * FROM cultivation_profiles WHERE device_id=?', (device_id,)).fetchone()
        if row is None:
            raise HTTPException(404, 'No cultivation profile for this device')
        return Cultivation(**json.loads(row['profile_json']), device_id=device_id, updated_at=row['updated_at'])

    @app.post('/api/v1/devices/{device_id}/care-advice', response_model=Advice, tags=['cultivation'])
    def device_advice(device_id: DeviceId, payload: AdviceInput):
        profile = get_cultivation(device_id)
        # A saved lack of drainage cannot be bypassed by the request default.
        context = payload.model_copy(update={'has_drainage': profile.has_drainage and payload.has_drainage})
        result = advise(species_or_404(profile.species_id), context)
        with closing(connect()) as conn:
            row = conn.execute('''SELECT * FROM readings WHERE device_id=?
                ORDER BY measured_at DESC, id DESC LIMIT 1''', (device_id,)).fetchone()
        if row is None:
            result.action = 'check_substrate'
            result.estimated_water_ml = None
            result.missing_inputs.append('recent_reading')
            result.messages.append('尚無裝置量測，先確認裝置與水箱狀態。')
        else:
            reading = as_reading(row)
            age = (datetime.now(timezone.utc) - reading.measured_at).total_seconds()
            if age > 300 or age < -60:
                result.action = 'check_substrate'
                result.estimated_water_ml = None
                result.missing_inputs.append('recent_reading')
                result.messages.append('量測過舊或時間超前，暫不提供裝置補水量。')
            elif reading.water_level == 'low':
                result.action = 'refill_tank'
                result.estimated_water_ml = None
                result.messages.append('水箱缺水，先補水並重新檢查介質。')
            elif reading.pump_running:
                result.action = 'pump_running'
                result.estimated_water_ml = None
                result.messages.append('裝置回報水泵正在運轉，勿重複澆水，先確認狀態。')
            result.messages.append(f'最新土壤讀值 {reading.soil_moisture:g}%，未用作物種專屬門檻。')
            if reading.source == 'simulated':
                result.messages.append('目前為模擬量測，建議僅供流程展示，非實體環境驗證。')
        # Remove positive watering prose if device evidence blocked the estimate.
        if result.action in ('check_substrate', 'refill_tank', 'pump_running'):
            result.messages = [m for m in result.messages if not m.startswith(('可考慮人工', '估算值是'))]
        return result

    # One origin for both the built dashboard and API, including phone/LAN access.
    frontend_dist = BASE_DIR.parent / 'frontend' / 'dist'
    if frontend_dist.is_dir():
        app.mount('/', StaticFiles(directory=frontend_dist, html=True), name='dashboard')
    return app


app = create_app()
