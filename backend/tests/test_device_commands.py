from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app

DEVICE = 'plant-01'
BASE = f'/api/v1/devices/{DEVICE}'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv('PLANT_ACCESS_TOKEN', raising=False)
    with TestClient(create_app(tmp_path / 'cmd.db', run_simulation=False)) as client:
        yield client


def upload(client, water='ok', pump=False, device=DEVICE):
    response = client.post('/api/v1/readings', json={
        'device_id': device, 'sample_id': str(uuid4()), 'soil_moisture': 25.0,
        'water_level': water, 'pump_running': pump, 'source': 'device',
        'measured_at': datetime.now(timezone.utc).isoformat()})
    assert response.status_code == 200


def send(client, action='water', command_id=None, **extra):
    return client.post(BASE + '/commands', json={'command_id': command_id or str(uuid4()), 'action': action} | extra)


def set_clock(client, seconds):
    commands = client.app.state.device_commands
    commands.clock = lambda: datetime.now(timezone.utc) + timedelta(seconds=seconds)


def test_water_command_full_flow(client):
    upload(client)
    created = send(client)
    assert created.status_code == 200
    command = created.json()
    assert command['status'] == 'queued' and command['action'] == 'water'

    polled = client.get(BASE + '/commands/pending').json()
    assert [c['command_id'] for c in polled] == [command['command_id']]
    assert polled[0]['status'] == 'delivered' and polled[0]['delivered_at']
    # A device that lost the response gets the same command again.
    assert len(client.get(BASE + '/commands/pending').json()) == 1

    done = client.post(f"{BASE}/commands/{command['command_id']}/result",
                       json={'status': 'done', 'pump_seconds': 3.0})
    assert done.status_code == 200 and done.json()['status'] == 'done'
    assert done.json()['pump_seconds'] == 3.0
    assert client.get(BASE + '/commands/pending').json() == []
    # The same report may be retried.
    assert client.post(f"{BASE}/commands/{command['command_id']}/result", json={'status': 'done'}).status_code == 200
    history = client.get(BASE + '/commands').json()
    assert [c['status'] for c in history] == ['done']


def test_command_id_is_idempotent(client):
    upload(client)
    command_id = str(uuid4())
    first = send(client, command_id=command_id).json()
    again = send(client, command_id=command_id)
    assert again.status_code == 200 and again.json() == first
    assert send(client, 'stop', command_id=command_id).status_code == 409
    assert len(client.get(BASE + '/commands').json()) == 1


def test_unknown_and_demo_devices(client):
    assert client.post('/api/v1/devices/nope/commands',
                       json={'command_id': str(uuid4()), 'action': 'water'}).status_code == 404
    assert client.get('/api/v1/devices/nope/status').status_code == 404
    assert client.get('/api/v1/devices/nope/commands/pending').status_code == 404
    assert client.post('/api/v1/devices/demo-x/commands',
                       json={'command_id': str(uuid4()), 'action': 'water'}).status_code == 409


def test_water_blocked_by_low_water_offline_and_duplicate(client):
    upload(client, water='low')
    low = send(client)
    assert low.status_code == 409 and '缺水' in low.json()['detail']

    upload(client, water='ok')
    assert send(client).status_code == 200
    duplicate = send(client)
    assert duplicate.status_code == 409 and '已有澆水命令' in duplicate.json()['detail']

    set_clock(client, 120)
    offline = send(client)
    assert offline.status_code == 409 and '離線' in offline.json()['detail']


def test_water_blocked_while_pump_reported_running(client):
    upload(client, pump=True)
    assert send(client).status_code == 409


def test_stop_cancels_queued_water_and_works_offline(client):
    upload(client)
    water = send(client).json()
    stop = send(client, 'stop')
    assert stop.status_code == 200
    history = {c['command_id']: c for c in client.get(BASE + '/commands').json()}
    assert history[water['command_id']]['status'] == 'cancelled'
    pending = client.get(BASE + '/commands/pending').json()
    assert [c['action'] for c in pending] == ['stop']

    set_clock(client, 3600)                      # device offline: stop is still accepted
    assert send(client, 'stop').status_code == 200


def test_delivered_water_is_not_cancelled_by_stop(client):
    upload(client)
    water = send(client).json()
    client.get(BASE + '/commands/pending')
    send(client, 'stop')
    history = {c['command_id']: c for c in client.get(BASE + '/commands').json()}
    assert history[water['command_id']]['status'] == 'delivered'
    pending = client.get(BASE + '/commands/pending').json()
    assert [c['action'] for c in pending] == ['water', 'stop']


def test_expired_command_is_not_delivered(client):
    upload(client)
    command = send(client, ttl_seconds=5).json()
    set_clock(client, 10)
    assert client.get(BASE + '/commands/pending').json() == []
    history = client.get(BASE + '/commands').json()
    assert history[0]['status'] == 'expired'
    late = client.post(f"{BASE}/commands/{command['command_id']}/result", json={'status': 'done'})
    assert late.status_code == 409


def test_result_rules(client):
    upload(client)
    command = send(client).json()
    url = f"{BASE}/commands/{command['command_id']}/result"
    assert client.post(f'{BASE}/commands/{uuid4()}/result', json={'status': 'done'}).status_code == 404
    rejected = client.post(url, json={'status': 'rejected', 'reason': 'water_low'})
    assert rejected.status_code == 200 and rejected.json()['reason'] == 'water_low'
    assert client.post(url, json={'status': 'done'}).status_code == 409
    assert client.post(url, json={'status': 'rejected', 'reason': 'water_low'}).status_code == 200


@pytest.mark.parametrize('body', [
    {'action': 'water'}, {'command_id': 'x', 'action': 'water'},
    {'command_id': str(uuid4()), 'action': 'dance'},
    {'command_id': str(uuid4()), 'action': 'water', 'ttl_seconds': 1},
    {'command_id': str(uuid4()), 'action': 'water', 'ttl_seconds': 301},
    {'command_id': str(uuid4()), 'action': 'water', 'ttl_seconds': '60'},
    {'command_id': str(uuid4()), 'action': 'water', 'extra': 1},
])
def test_invalid_command_payloads(client, body):
    upload(client)
    assert client.post(BASE + '/commands', json=body).status_code == 422
    assert client.get(BASE + '/commands/pending').json() == []


@pytest.mark.parametrize('body', [
    {'status': 'queued'}, {'status': 'done', 'pump_seconds': -1},
    {'status': 'done', 'pump_seconds': 61}, {'status': 'rejected', 'reason': 'x' * 81},
])
def test_invalid_result_payloads(client, body):
    upload(client)
    command = send(client).json()
    assert client.post(f"{BASE}/commands/{command['command_id']}/result", json=body).status_code == 422


def test_status_online_offline_and_blocking(client):
    upload(client)
    status = client.get(BASE + '/status').json()
    assert status['online'] is True and status['can_water'] is True and status['blocked_reason'] is None
    assert status['water_level'] == 'ok' and status['pending_command'] is None

    command = send(client).json()
    status = client.get(BASE + '/status').json()
    assert status['pending_command']['command_id'] == command['command_id']
    assert status['can_water'] is False and '已有澆水命令' in status['blocked_reason']

    set_clock(client, 120)
    status = client.get(BASE + '/status').json()
    assert status['online'] is False and status['can_water'] is False
    assert status['blocked_reason'] == '裝置離線' and status['pending_command'] is None   # expired by then


def test_history_limit_and_isolation(client):
    upload(client)
    upload(client, device='other-device')
    for _ in range(3):
        assert send(client, 'stop').status_code == 200
    assert len(client.get(BASE + '/commands?limit=2').json()) == 2
    assert client.get(BASE + '/commands?limit=0').status_code == 422
    assert client.get('/api/v1/devices/other-device/commands').json() == []


def test_access_token_protects_command_routes(tmp_path, monkeypatch):
    monkeypatch.setenv('PLANT_ACCESS_TOKEN', 'x' * 32)
    with TestClient(create_app(tmp_path / 'auth.db', run_simulation=False)) as client:
        assert client.get(BASE + '/commands/pending').status_code == 401
        assert client.get(BASE + '/commands/pending',
                          headers={'Authorization': 'Bearer ' + 'x' * 32}).status_code == 404
