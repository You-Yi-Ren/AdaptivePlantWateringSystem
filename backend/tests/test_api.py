from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend.main import create_app


def sample(**changes):
    data = {
        'device_id': 'sim-plant-01', 'sample_id': str(uuid4()),
        'soil_moisture': 28.5, 'water_level': 'ok', 'pump_running': False,
        'source': 'simulated', 'measured_at': datetime.now(timezone.utc).isoformat(),
    }
    return data | changes


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / 'test.db')) as client:
        yield client


def test_ingest_latest_and_persistence(tmp_path):
    path = tmp_path / 'persistent.db'
    payload = sample()
    with TestClient(create_app(path)) as client:
        assert client.get('/health').json()['database'] == 'ok'
        response = client.post('/api/v1/readings', json=payload)
        assert response.status_code == 200
        assert response.json()['duplicate'] is False
    with TestClient(create_app(path)) as client:
        latest = client.get('/api/v1/devices/sim-plant-01/readings/latest').json()
        assert latest['sample_id'] == payload['sample_id']
        assert latest['source'] == 'simulated'
        assert latest['pump_running'] is False
        assert client.get('/api/v1/devices').json()[0]['reading_count'] == 1


def test_retry_and_conflicting_sample(client):
    payload = sample()
    first = client.post('/api/v1/readings', json=payload).json()
    retry = client.post('/api/v1/readings', json=payload).json()
    assert retry['duplicate'] is True
    assert first['reading'] == retry['reading']
    assert client.post('/api/v1/readings', json=payload | {'soil_moisture': 50}).status_code == 409
    assert len(client.get('/api/v1/devices/sim-plant-01/readings').json()['items']) == 1


def test_delayed_upload_does_not_replace_latest_and_devices_are_isolated(client):
    now = datetime.now(timezone.utc)
    for data in [sample(measured_at=now.isoformat()),
                 sample(measured_at=(now - timedelta(hours=1)).isoformat()),
                 sample(device_id='other-device')]:
        assert client.post('/api/v1/readings', json=data).status_code == 200
    latest = client.get('/api/v1/devices/sim-plant-01/readings/latest').json()
    assert datetime.fromisoformat(latest['measured_at']) == now
    page = client.get('/api/v1/devices/sim-plant-01/readings?limit=1&offset=1').json()
    assert len(page['items']) == 1
    assert datetime.fromisoformat(page['items'][0]['measured_at']) == now - timedelta(hours=1)
    assert len(client.get('/api/v1/devices').json()) == 2


@pytest.mark.parametrize('changes', [
    {'soil_moisture': -1}, {'soil_moisture': 101}, {'soil_moisture': True},
    {'soil_moisture': 'dry'}, {'water_level': 'unknown'}, {'pump_running': 'false'},
    {'sample_id': 'not-a-uuid'}, {'device_id': '../bad'}, {'source': 'real-ish'},
    {'measured_at': '2026-01-01T00:00:00'},
    {'measured_at': (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()},
    {'unrecognized': 1},
])
def test_invalid_data_rejected_without_writes(client, changes):
    assert client.post('/api/v1/readings', json=sample(**changes)).status_code == 422
    assert client.get('/api/v1/devices').json() == []


def test_empty_device_and_pagination_validation(client):
    assert client.get('/api/v1/devices/missing/readings/latest').status_code == 404
    assert client.get('/api/v1/devices/missing/readings').json()['items'] == []
    for query in ['limit=0', 'limit=201', 'offset=-1']:
        assert client.get('/api/v1/devices/missing/readings?' + query).status_code == 422


def test_timezone_normalization(client):
    assert client.post('/api/v1/readings', json=sample(measured_at='2026-01-01T08:00:00+08:00')).status_code == 200
    latest = client.get('/api/v1/devices/sim-plant-01/readings/latest').json()
    assert datetime.fromisoformat(latest['measured_at']) == datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_local_frontend_cors(client):
    response = client.options('/api/v1/readings', headers={
        'Origin': 'http://localhost:5173', 'Access-Control-Request-Method': 'POST',
        'Access-Control-Request-Headers': 'content-type',
    })
    assert response.status_code == 200
    assert response.headers['access-control-allow-origin'] == 'http://localhost:5173'
    assert 'access-control-allow-origin' not in client.get('/health', headers={'Origin': 'https://example.com'}).headers
