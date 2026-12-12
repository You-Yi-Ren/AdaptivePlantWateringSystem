from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app

BASE = '/api/v1/simulation/devices'
DEVICE = BASE + '/demo-test'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv('PLANT_ACCESS_TOKEN', raising=False)
    with TestClient(create_app(tmp_path / 'sim.db', run_simulation=False)) as client:
        yield client


def create(client, species='pothos'):
    response = client.post(BASE, json={'device_id': 'demo-test', 'species_id': species})
    assert response.status_code == 201
    return response.json()


def scenario(client, moisture=25, water='ok', online=True):
    response = client.put(DEVICE + '/scenario', json={'soil_moisture': moisture, 'water_level': water, 'online': online})
    assert response.status_code == 200
    return response.json()


def command(client, action, request_id=None):
    return client.post(DEVICE + '/commands', json={'request_id': request_id or str(uuid4()), 'action': action})


def tick(client, timestamp):
    client.app.state.simulation.tick(timestamp)
    return client.get(DEVICE).json()


@pytest.mark.parametrize('species,should_run', [('pothos', True), ('peace-lily', True), ('aloe-vera', False), ('snake-plant', False), ('jade-plant', False)])
def test_species_drives_automatic_watering(client, species, should_run):
    create(client, species)
    s = scenario(client)
    assert command(client, 'auto_on').status_code == 200
    s = tick(client, s['last_tick'] + 1)
    assert s['pump_running'] is should_run
    assert s['source'] == 'simulated' and s['hardware_control'] is False
    assert client.get('/api/v1/devices/demo-test/readings/latest').json()['pump_running'] is should_run


def test_reaches_target_stops_and_cools_down(client):
    create(client)
    s = scenario(client, 28)
    command(client, 'auto_on')
    t = s['last_tick']
    for i in range(1, 12):
        s = tick(client, t + i)
    assert not s['pump_running'] and s['auto']
    assert s['soil_moisture'] >= s['target']
    assert any(e['kind'] == 'pump_stopped' and '目標' in e['reason'] for e in s['events'])
    assert command(client, 'water').status_code == 409


def test_manual_pulse_has_duration_limit(client):
    create(client)
    s = scenario(client, 1)
    result = command(client, 'water').json()
    for i in range(1, 12):
        s = tick(client, result['pump_started'] + i)
    assert not s['pump_running']
    events = [e for e in s['events'] if e['kind'] == 'pump_stopped']
    assert len(events) == 1 and events[0]['duration_seconds'] == 10
    assert '上限' in events[0]['reason']


@pytest.mark.parametrize('moisture,water,online', [(25, 'low', True), (25, 'ok', False), (0, 'ok', True), (100, 'ok', True)])
def test_invalid_conditions_block_start_and_stop_running_pump(client, moisture, water, online):
    create(client)
    scenario(client)
    assert command(client, 'water').json()['pump_running']
    s = scenario(client, moisture, water, online)
    assert not s['pump_running']
    assert command(client, 'water').status_code == 409
    assert command(client, 'auto_on').status_code == 409


def test_stop_disarms_auto_and_does_not_restart(client):
    create(client)
    s = scenario(client)
    command(client, 'auto_on')
    tick(client, s['last_tick'] + 1)
    s = command(client, 'stop').json()
    assert not s['pump_running'] and not s['auto']
    for i in range(2, 26):
        s = tick(client, s['last_tick'] + 1)
    assert not s['pump_running']


def test_command_retries_and_concurrent_requests_start_once(client):
    create(client)
    scenario(client)
    req = str(uuid4())
    assert command(client, 'water', req).status_code == 200
    assert command(client, 'water', req).status_code == 200
    assert command(client, 'stop', req).status_code == 409
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: command(client, 'water').status_code, range(8)))
    assert results == [409] * 8
    s = client.get(DEVICE).json()
    assert len([e for e in s['events'] if e['kind'] == 'pump_started']) == 1


def test_growth_settings_and_two_clients_share_state(client):
    create(client)
    command(client, 'auto_on')
    response = client.put(DEVICE + '/settings', json={'species_id': 'aloe-vera', 'growth_stage': 'seedling', 'symptom': 'yellow_leaves'})
    assert response.status_code == 200
    s = response.json()
    assert not s['auto'] and s['threshold'] == 20
    assert any('黃葉' in text for text in s['advice'])
    assert any('幼苗' in text for text in s['advice'])
    other = TestClient(client.app)  # No second lifespan: represents another browser.
    assert other.get(DEVICE).json()['species_id'] == 'aloe-vera'
    assert other.get(DEVICE).json()['events'] == s['events']


def test_stale_commands_and_scheduler_gap(client):
    create(client)
    scenario(client)
    engine = client.app.state.simulation
    from contextlib import closing
    with closing(engine.connect()) as conn, conn:
        s = engine.load(conn, 'demo-test')
        s['last_seen'] -= 60
        engine.save(conn, s)
    assert command(client, 'water').status_code == 409
    s = scenario(client)
    command(client, 'auto_on')
    tick(client, s['last_tick'] + 1)
    s = tick(client, s['last_tick'] + 30)
    assert not s['pump_running'] and not s['auto']


def test_restart_preserves_records_but_disarms(tmp_path, monkeypatch):
    monkeypatch.delenv('PLANT_ACCESS_TOKEN', raising=False)
    path = tmp_path / 'restart.db'
    with TestClient(create_app(path, run_simulation=False)) as c:
        create(c)
        scenario(c)
        command(c, 'auto_on')
        s = c.get(DEVICE).json()
        tick(c, s['last_tick'] + 1)
    with TestClient(create_app(path, run_simulation=False)) as c:
        s = c.get(DEVICE).json()
        assert not s['auto'] and not s['online'] and not s['pump_running']
        assert any(e['kind'] == 'pump_started' for e in s['events'])


def test_reserved_id_and_validation(client):
    assert client.post(BASE, json={'device_id': 'real-device', 'species_id': 'pothos'}).status_code == 422
    assert client.post(BASE, json={'device_id': 'demo-test', 'species_id': 'unknown'}).status_code == 404
    create(client)
    assert client.post(BASE, json={'device_id': 'demo-test', 'species_id': 'pothos'}).status_code == 409
    assert client.post('/api/v1/readings', json={'device_id': 'demo-test', 'sample_id': str(uuid4()), 'soil_moisture': 20., 'water_level': 'ok', 'pump_running': False, 'source': 'device', 'measured_at': datetime.now(timezone.utc).isoformat()}).status_code == 409
    assert client.put(DEVICE + '/scenario', json={'soil_moisture': 101, 'water_level': 'ok', 'online': True}).status_code == 422


def test_remote_auth_required_and_token_protects_reads_and_writes(tmp_path, monkeypatch):
    monkeypatch.delenv('PLANT_ACCESS_TOKEN', raising=False)
    with TestClient(create_app(tmp_path / 'remote.db', run_simulation=False), client=('192.168.1.99', 1234)) as c:
        assert c.get(BASE).status_code == 403
    token = 'test-token-for-remote-demo-123456'
    monkeypatch.setenv('PLANT_ACCESS_TOKEN', token)
    with TestClient(create_app(tmp_path / 'auth.db', run_simulation=False), client=('192.168.1.99', 1234)) as c:
        assert c.get(BASE).status_code == 401
        assert c.post(BASE, json={'device_id': 'demo-test', 'species_id': 'pothos'}).status_code == 401
        c.headers['Authorization'] = 'Bearer ' + token
        create(c)
        assert c.get(DEVICE).status_code == 200
        assert command(c, 'auto_on').status_code == 200


def test_preflight_allows_authorization(client):
    response = client.options(BASE, headers={'Origin': 'http://localhost:5173', 'Access-Control-Request-Method': 'POST', 'Access-Control-Request-Headers': 'authorization,content-type'})
    assert response.status_code == 200
