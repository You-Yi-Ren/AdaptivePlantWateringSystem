"""Phase 1: local telemetry ingestion and queries; no pump commands."""

from contextlib import asynccontextmanager, closing
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sqlite3
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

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


def create_app(db_path: str | Path | None = None) -> FastAPI:
    database = Path(db_path or os.getenv('PLANT_DB_PATH', str(BASE_DIR / 'data' / 'plant.db')))

    def connect() -> sqlite3.Connection:
        conn = sqlite3.connect(database, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database.parent.mkdir(parents=True, exist_ok=True)
        with closing(connect()) as conn:
            conn.executescript((BASE_DIR / 'schema.sql').read_text(encoding='utf-8'))
            conn.commit()
        yield

    app = FastAPI(
        title='Adaptive Plant Watering API', version='0.1.0', lifespan=lifespan,
        description='第一階段：感測資料上傳、儲存與查詢。僅供本機開發，尚未提供登入與水泵命令。',
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'],
        allow_methods=['GET', 'POST'], allow_headers=['Content-Type'],
    )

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

    return app


app = create_app()
