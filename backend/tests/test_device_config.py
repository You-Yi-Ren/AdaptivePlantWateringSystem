from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.device_config import fit_drying
from backend.main import create_app

DEVICE = 'plant-01'
BASE = f'/api/v1/devices/{DEVICE}'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv('PLANT_ACCESS_TOKEN', raising=False)
    with TestClient(create_app(tmp_path / 'cfg.db', run_simulation=False)) as client:
        yield client


def upload(client, moisture=25.0, minutes_ago=0.0, pump=False, water='ok'):
    when = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    r = client.post('/api/v1/readings', json={
        'device_id': DEVICE, 'sample_id': str(uuid4()), 'soil_moisture': moisture,
        'water_level': water, 'pump_running': pump, 'source': 'device', 'measured_at': when.isoformat()})
    assert r.status_code == 200, r.text


def test_defaults_before_any_config(client):
    body = client.get(BASE + '/config').json()
    assert body['version'] == 0 and body['auto_enabled'] is False
    assert body['effective_dry_pct'] == 30 and body['threshold_source'] == 'default'


def test_species_sets_threshold_and_custom_overrides(client):
    r = client.put(BASE + '/config', json={'species_id': 'snake-plant'})
    assert r.status_code == 200
    assert r.json()['effective_dry_pct'] == 15 and r.json()['threshold_source'] == 'species_demo'
    r = client.put(BASE + '/config', json={'species_id': 'snake-plant', 'dry_pct': 22})
    assert r.json()['effective_dry_pct'] == 22 and r.json()['threshold_source'] == 'custom'
    assert r.json()['version'] == 2


def test_same_config_keeps_version(client):
    client.put(BASE + '/config', json={'species_id': 'pothos'})
    again = client.put(BASE + '/config', json={'species_id': 'pothos'})
    assert again.json()['version'] == 1


@pytest.mark.parametrize('payload', [
    {'species_id': 'cactus-x'}, {'dry_pct': 3}, {'dry_pct': 90}, {'pump_seconds': 6},
    {'pump_seconds': 0}, {'cooldown_seconds': 10}, {'dry_samples': 1}, {'auto_enabled': 'yes'},
    {'raw_dry': 500, 'raw_wet': 520}, {'raw_wet': 2000}, {'unknown': 1},
])
def test_invalid_config_rejected(client, payload):
    import json
    r = client.put(BASE + '/config', content=json.dumps(payload),
                   headers={'content-type': 'application/json'})
    assert r.status_code == 422


def test_demo_devices_refused(client):
    assert client.put('/api/v1/devices/demo-pothos-01/config', json={}).status_code == 409
    assert client.get('/api/v1/devices/demo-pothos-01/sync').status_code == 409


def test_sync_is_flat_and_carries_config(client):
    client.put(BASE + '/config', json={'species_id': 'pothos', 'auto_enabled': True, 'pump_seconds': 2})
    body = client.get(BASE + '/sync').json()
    assert body == {'cfg_ver': 1, 'auto': 1, 'dry_pct': 30.0, 'samples': 3, 'pump_s': 2, 'cool_s': 60,
                    'raw_dry': 0, 'raw_wet': 700, 'cmd_id': '', 'cmd': 'none'}
    assert all(not isinstance(v, (dict, list)) for v in body.values())


def test_sync_delivers_command_and_stop_has_priority(client):
    upload(client)
    water = str(uuid4())
    assert client.post(BASE + '/commands', json={'command_id': water, 'action': 'water'}).status_code == 200
    first = client.get(BASE + '/sync').json()
    assert first['cmd'] == 'water' and first['cmd_id'] == water
    # still delivered (not yet reported) -> offered again, device must de-duplicate
    assert client.get(BASE + '/sync').json()['cmd_id'] == water
    stop = str(uuid4())
    client.post(BASE + '/commands', json={'command_id': stop, 'action': 'stop'})
    assert client.get(BASE + '/sync').json()['cmd'] == 'stop'
    status = client.get(BASE + '/commands').json()
    assert {c['command_id']: c['status'] for c in status}[water] in ('delivered', 'cancelled')


def test_sync_expired_command_not_offered(client):
    upload(client)
    cid = str(uuid4())
    client.post(BASE + '/commands', json={'command_id': cid, 'action': 'water', 'ttl_seconds': 5})
    client.app.state.device_commands.clock = lambda: datetime.now(timezone.utc) + timedelta(seconds=30)
    assert client.get(BASE + '/sync').json()['cmd'] == 'none'


def test_sync_works_before_first_reading(client):
    assert client.get(BASE + '/sync').status_code == 200


def test_fit_drying_slope():
    pts = [(i / 60, 50 - 6 * (i / 60)) for i in range(0, 30)]   # -6 %/h
    assert fit_drying(pts) == pytest.approx(-6, abs=1e-6)
    assert fit_drying(pts[:3]) is None
    assert fit_drying([(0.0, 50)] * 10) is None


def test_forecast_after_watering(client):
    # watering jump 20 -> 60, then a slow decline of ~6 %/h
    upload(client, 20, minutes_ago=60)
    for i in range(30):
        upload(client, round(60 - 0.1 * i, 2), minutes_ago=50 - i)   # 0.1 per minute = 6 %/h
    client.put(BASE + '/config', json={'dry_pct': 40})
    r = client.get(BASE + '/forecast').json()
    assert r['drying_rate_pct_per_hour'] == pytest.approx(-6, abs=0.3)
    assert r['hours_until_threshold'] == pytest.approx((57.1 - 40) / 6, abs=0.3)


def test_forecast_insufficient_and_flat(client):
    upload(client, 40)
    r = client.get(BASE + '/forecast').json()
    assert r['hours_until_threshold'] is None and '資料不足' in r['note']
    assert client.get('/api/v1/devices/none-yet/forecast').status_code == 404


def test_token_required_for_config(tmp_path, monkeypatch):
    monkeypatch.setenv('PLANT_ACCESS_TOKEN', 'x' * 32)
    with TestClient(create_app(tmp_path / 't.db', run_simulation=False)) as c:
        assert c.get(BASE + '/sync').status_code == 401
        assert c.get(BASE + '/sync', headers={'Authorization': 'Bearer ' + 'x' * 32}).status_code == 200
