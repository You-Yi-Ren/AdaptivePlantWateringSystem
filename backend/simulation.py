"""Server-driven virtual devices. Never dispatches hardware commands.

All thresholds, drying rate and pump response below are demonstration parameters,
not agronomic recommendations or calibrated volumetric water content.
"""
import json
from contextlib import closing
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from backend.catalog import BY_ID

DEMO_BANDS = {'pothos': (30, 55), 'peace-lily': (35, 60),
              'snake-plant': (15, 35), 'jade-plant': (20, 40), 'aloe-vera': (20, 40)}
MAX_SECONDS = 10
COOLDOWN_SECONDS = 20
FRESH_SECONDS = 5


class Settings(BaseModel):
    model_config = ConfigDict(extra='forbid')
    species_id: str
    growth_stage: Literal['seedling', 'growing', 'mature'] = 'growing'
    symptom: Literal['none', 'yellow_leaves', 'wilting', 'slow_growth'] = 'none'


class CreateDevice(Settings):
    device_id: str = Field(pattern=r'^demo-[A-Za-z0-9_-]{1,50}$')


class Scenario(BaseModel):
    model_config = ConfigDict(extra='forbid')
    soil_moisture: float = Field(ge=0, le=100, allow_inf_nan=False)
    water_level: Literal['ok', 'low']
    online: bool = Field(strict=True)


class Command(BaseModel):
    model_config = ConfigDict(extra='forbid')
    request_id: UUID
    action: Literal['auto_on', 'auto_off', 'water', 'stop']


def stamp(now):
    return datetime.fromtimestamp(now, timezone.utc).isoformat(timespec='microseconds')


class Simulation:
    def __init__(self, connect):
        self.connect = connect

    def load(self, conn, device_id):
        row = conn.execute('SELECT state_json FROM simulation_devices WHERE device_id=?', (device_id,)).fetchone()
        if row is None:
            raise HTTPException(404, '找不到模擬裝置')
        return json.loads(row[0])

    def save(self, conn, s):
        conn.execute('UPDATE simulation_devices SET state_json=? WHERE device_id=?',
                     (json.dumps(s), s['device_id']))

    def event(self, conn, s, kind, reason, now, duration=None):
        conn.execute('INSERT INTO watering_events(device_id,kind,reason,created_at,moisture,duration_seconds) VALUES(?,?,?,?,?,?)',
                     (s['device_id'], kind, reason, stamp(now), s['soil_moisture'], duration))

    def reading(self, conn, s, now):
        conn.execute('''INSERT INTO readings(device_id,sample_id,soil_moisture,water_level,pump_running,source,measured_at,received_at)
                     VALUES(?,?,?,?,?,'simulated',?,?)''',
                     (s['device_id'], str(uuid4()), s['soil_moisture'], s['water_level'], int(s['pump_running']), stamp(now), stamp(now)))
        s['last_seen'] = now

    def stop(self, conn, s, reason, now):
        if s['pump_running']:
            self.event(conn, s, 'pump_stopped', reason, now, round(min(MAX_SECONDS, max(0, now - s['pump_started'])), 2))
            s['pump_running'] = False
            s['cooldown_until'] = now + COOLDOWN_SECONDS
        s['reason'] = reason

    def start(self, conn, s, reason, now):
        s.update(pump_running=True, pump_started=now, reason=reason)
        self.event(conn, s, 'pump_started', reason, now)

    def block(self, s, now):
        if not s['online'] or now - s['last_seen'] > FRESH_SECONDS:
            return '裝置離線或資料過期'
        if s['water_level'] == 'low':
            return '水箱缺水，請補水'
        if not 0 < s['soil_moisture'] < 100:
            return '感測值位於端點，請檢查感測器'
        if now < s['cooldown_until']:
            return '等待水分滲透，冷卻中'
        return None

    def initialize(self, now):
        # A restart must not silently resume a previously running pump or auto mode.
        with closing(self.connect()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            for row in conn.execute('SELECT state_json FROM simulation_devices').fetchall():
                s = json.loads(row[0])
                self.stop(conn, s, '服務重新啟動，請重新啟用自動模式', now)
                s.update(auto=False, online=False, last_tick=now)
                self.save(conn, s)

    def tick(self, now):
        with closing(self.connect()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            for row in conn.execute('SELECT state_json FROM simulation_devices').fetchall():
                s = json.loads(row[0])
                elapsed = max(0, now - s['last_tick'])
                s['last_tick'] = now
                if not s['online']:
                    self.stop(conn, s, '裝置離線', now)
                elif elapsed > FRESH_SECONDS:
                    # Scheduler gaps must never create imaginary watering while unattended.
                    self.stop(conn, s, '更新中斷，已停泵並關閉自動模式', now)
                    s['auto'] = False
                    self.reading(conn, s, now)
                else:
                    if s['pump_running']:
                        if s['water_level'] == 'low' or not 0 < s['soil_moisture'] < 100:
                            self.stop(conn, s, '水位或感測值異常', now)
                        else:
                            remaining = max(0, MAX_SECONDS - (s['last_tick'] - elapsed - s['pump_started']))
                            s['soil_moisture'] = min(100, s['soil_moisture'] + min(elapsed, remaining) * 3)
                            if s['soil_moisture'] >= DEMO_BANDS[s['species_id']][1]:
                                self.stop(conn, s, '已達展示用目標水分', now)
                            elif now - s['pump_started'] >= MAX_SECONDS:
                                self.stop(conn, s, '已達單次澆水時間上限', now)
                    elif 0 < s['soil_moisture'] < 100:
                        s['soil_moisture'] = max(0.1, s['soil_moisture'] - elapsed * 0.05)
                    self.reading(conn, s, now)
                    blocked = self.block(s, now)
                    if not s['pump_running']:
                        s['reason'] = blocked or ('水分充足，持續監測' if s['auto'] else '手動模式，等待操作')
                        if s['auto'] and not blocked and s['soil_moisture'] < DEMO_BANDS[s['species_id']][0]:
                            self.start(conn, s, '低於植物展示門檻，自動澆水', now)
                            self.reading(conn, s, now)
                self.save(conn, s)

    def snapshot(self, device_id, now):
        with closing(self.connect()) as conn:
            s = self.load(conn, device_id)
            events = [dict(r) for r in conn.execute('SELECT * FROM watering_events WHERE device_id=? ORDER BY id DESC LIMIT 30', (device_id,))]
        low, target = DEMO_BANDS[s['species_id']]
        advice = ['以下為規則式建議，生長階段與症狀由使用者填寫，並非自動診斷。']
        if s['growth_stage'] == 'seedling':
            advice.append('幼苗階段：記錄新葉與介質乾濕變化；實際澆水參數需依盆器與介質校正。')
        elif s['growth_stage'] == 'growing':
            advice.append('成長階段：定期記錄株高與葉片變化，觀察光照是否符合圖鑑條件。')
        else:
            advice.append('成熟階段：持續觀察根系空間、介質排水與新葉狀態。')
        symptom = s['symptom']
        if symptom == 'yellow_leaves':
            advice.append('黃葉可能有多種原因；先檢查介質是否長期潮濕、排水與光照，勿僅因黃葉而加水。')
        elif symptom == 'wilting':
            advice.append('萎蔫時先確認介質乾濕；若介質仍濕，先檢查根系與環境，勿直接追加澆水。')
        elif symptom == 'slow_growth':
            advice.append('生長緩慢時記錄光照、溫度與季節變化，再與植物圖鑑條件比較。')
        if not s['online'] or now - s['last_seen'] > FRESH_SECONDS:
            advice.append('裝置離線或資料過期，請恢復連線後再判讀水分。')
        elif s['soil_moisture'] < low:
            advice.append('目前低於此植物的展示用門檻；這是模擬缺水判斷，不能當作實體植物量測結論。')
        return s | {'threshold': low, 'target': target, 'species_name': BY_ID[s['species_id']].name,
                    'source': 'simulated', 'hardware_control': False, 'events': events, 'advice': advice,
                    'cooldown_seconds': round(max(0, s['cooldown_until'] - now), 1),
                    'max_pump_seconds': MAX_SECONDS, 'blocked_reason': self.block(s, now)}

    def router(self):
        router = APIRouter(prefix='/api/v1/simulation', tags=['simulation only'])
        clock = lambda: datetime.now(timezone.utc).timestamp()

        @router.get('/devices')
        def devices():
            with closing(self.connect()) as conn:
                return [r[0] for r in conn.execute('SELECT device_id FROM simulation_devices ORDER BY device_id')]

        @router.post('/devices', status_code=201)
        def create(payload: CreateDevice):
            if payload.species_id not in BY_ID:
                raise HTTPException(404, '找不到植物')
            now = clock()
            s = payload.model_dump() | dict(soil_moisture=45., water_level='ok', online=True,
                auto=False, pump_running=False, pump_started=0., cooldown_until=0.,
                last_seen=now, last_tick=now, reason='手動模式，等待操作')
            with closing(self.connect()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                if conn.execute('SELECT 1 FROM readings WHERE device_id=?', (payload.device_id,)).fetchone() or conn.execute('SELECT 1 FROM simulation_devices WHERE device_id=?', (payload.device_id,)).fetchone():
                    raise HTTPException(409, '裝置名稱已存在，請選擇既有裝置或換一個名稱')
                conn.execute('INSERT INTO simulation_devices VALUES (?,?)', (payload.device_id, json.dumps(s)))
                self.reading(conn, s, now)
                self.event(conn, s, 'created', '建立模擬裝置', now)
            return self.snapshot(payload.device_id, now)

        @router.get('/devices/{device_id}')
        def state(device_id: str):
            return self.snapshot(device_id, clock())

        @router.put('/devices/{device_id}/settings')
        def settings(device_id: str, payload: Settings):
            if payload.species_id not in BY_ID:
                raise HTTPException(404, '找不到植物')
            now = clock()
            with closing(self.connect()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                s = self.load(conn, device_id)
                self.stop(conn, s, '設定已變更，請重新啟用自動模式', now)
                s.update(payload.model_dump(), auto=False)
                self.event(conn, s, 'settings', '更新植物、生長階段與觀察症狀', now)
                self.save(conn, s)
            return self.snapshot(device_id, now)

        @router.put('/devices/{device_id}/scenario')
        def scenario(device_id: str, payload: Scenario):
            now = clock()
            with closing(self.connect()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                s = self.load(conn, device_id)
                s.update(payload.model_dump(), last_tick=now)
                if not s['online'] or s['water_level'] == 'low' or not 0 < s['soil_moisture'] < 100 or s['soil_moisture'] >= DEMO_BANDS[s['species_id']][1]:
                    self.stop(conn, s, '情境變更，已停止澆水', now)
                if s['online']:
                    self.reading(conn, s, now)
                self.event(conn, s, 'scenario', '調整模擬水分、水箱或連線狀態', now)
                self.save(conn, s)
            return self.snapshot(device_id, now)

        @router.post('/devices/{device_id}/commands')
        def command(device_id: str, payload: Command):
            now = clock()
            with closing(self.connect()) as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                s = self.load(conn, device_id)
                old = conn.execute('SELECT action FROM simulation_commands WHERE device_id=? AND request_id=?', (device_id, str(payload.request_id))).fetchone()
                if old:
                    if old[0] != payload.action:
                        raise HTTPException(409, '同一 request_id 不可用於不同指令')
                else:
                    if payload.action in ('auto_on', 'water'):
                        blocked = self.block(s, now)
                        if blocked:
                            raise HTTPException(409, blocked)
                    if payload.action == 'water':
                        if s['auto'] or s['pump_running']:
                            raise HTTPException(409, '請先關閉自動模式，並等待本次澆水結束')
                        if s['soil_moisture'] >= DEMO_BANDS[s['species_id']][1]:
                            raise HTTPException(409, '水分已達目標，暫不追加澆水')
                        self.start(conn, s, '使用者遠端手動澆水（模擬）', now)
                    elif payload.action == 'auto_on':
                        s['auto'] = True
                        s['reason'] = '已開啟自動模式，等待下一次水分判斷'
                    else:
                        s['auto'] = False
                        self.stop(conn, s, '使用者停止澆水並關閉自動模式', now)
                    labels = {'auto_on': '開啟自動澆水', 'auto_off': '關閉自動澆水',
                              'water': '手動澆水指令', 'stop': '停止並關閉自動模式'}
                    self.event(conn, s, 'command', labels[payload.action], now)
                    if s['online']:
                        self.reading(conn, s, now)
                    self.save(conn, s)
                    conn.execute('INSERT INTO simulation_commands VALUES(?,?,?)', (device_id, str(payload.request_id), payload.action))
            return self.snapshot(device_id, now)

        return router
