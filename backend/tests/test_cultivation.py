from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / 'care.db')) as client:
        yield client


def test_catalog_search_and_sources(client):
    plants = client.get('/api/v1/plant-catalog').json()
    assert len(plants) == 5
    assert len({p['id'] for p in plants}) == 5
    for p in plants:
        assert p['source_urls'] and p['reviewed_on']
        assert p['temperature_c'][0] < p['temperature_c'][1]
        assert client.get('/api/v1/plant-catalog/' + p['id']).json() == p
    assert client.get('/api/v1/plant-catalog?q=綠蘿').json()[0]['id'] == 'pothos'
    assert client.get('/api/v1/plant-catalog?q=ALOE&watering_need=low').json()[0]['id'] == 'aloe-vera'
    assert client.get('/api/v1/plant-catalog?q=nonexistent').json() == []
    assert client.get('/api/v1/plant-catalog/unknown').status_code == 404
    assert client.get('/api/v1/plant-catalog?watering_need=invalid').status_code == 422


def test_no_unjustified_volume_or_control(client):
    result = client.post('/api/v1/plant-catalog/pothos/advice', json={}).json()
    assert result['action'] == 'check_substrate'
    assert result['estimated_water_ml'] is None
    assert result['automatic_control'] is False
    assert 'substrate_state' in result['missing_inputs']
    result = client.post('/api/v1/plant-catalog/pothos/advice', json={'substrate_state': 'dry'}).json()
    assert result['action'] == 'consider_watering'
    assert result['estimated_water_ml'] is None


def test_species_specific_trigger_and_weight_estimate(client):
    context = {'substrate_state': 'top_dry', 'current_pot_weight_g': 800,
               'drained_reference_weight_g': 950}
    pothos = client.post('/api/v1/plant-catalog/pothos/advice', json=context).json()
    aloe = client.post('/api/v1/plant-catalog/aloe-vera/advice', json=context).json()
    assert pothos['estimated_water_ml'] == 150
    assert aloe['action'] == 'wait' and aloe['estimated_water_ml'] is None
    assert client.post('/api/v1/plant-catalog/aloe-vera/advice',
                       json=context | {'substrate_state': 'dry'}).json()['estimated_water_ml'] == 150
    # Pot geometry is not silently used as a universal species water coefficient.
    assert '同一盆器' in pothos['estimate_basis']


@pytest.mark.parametrize('context,action', [
    ({'has_drainage': False, 'substrate_state': 'dry'}, 'fix_drainage'),
    ({'substrate_state': 'wet'}, 'wait'),
    ({'substrate_state': 'dry', 'current_pot_weight_g': 1000,
      'drained_reference_weight_g': 950}, 'check_substrate'),
])
def test_no_estimate_when_conditions_unsuitable(client, context, action):
    result = client.post('/api/v1/plant-catalog/pothos/advice', json=context).json()
    assert result['action'] == action
    assert result['estimated_water_ml'] is None


def test_environment_advice(client):
    result = client.post('/api/v1/plant-catalog/pothos/advice', json={
        'temperature_c': 35, 'light': 'direct_sun'}).json()
    assert any('高於' in m for m in result['messages'])
    assert any('光照' in m for m in result['messages'])


@pytest.mark.parametrize('context', [
    {'current_pot_weight_g': 800}, {'temperature_c': 100},
    {'light': 'invalid'}, {'soil_moisture': 20},
    {'current_pot_weight_g': -1, 'drained_reference_weight_g': 950},
])
def test_invalid_context(client, context):
    assert client.post('/api/v1/plant-catalog/pothos/advice', json=context).status_code == 422


def test_cultivation_persistence_and_isolation(tmp_path):
    path = tmp_path / 'persistent.db'
    with TestClient(create_app(path)) as client:
        assert client.put('/api/v1/devices/demo/cultivation', json={
            'species_id': 'pothos', 'name': '窗邊黃金葛', 'pot_diameter_cm': 15}).status_code == 200
    with TestClient(create_app(path)) as client:
        assert client.get('/api/v1/devices/demo/cultivation').json()['name'] == '窗邊黃金葛'
        assert client.get('/api/v1/devices/other/cultivation').status_code == 404
        assert client.put('/api/v1/devices/demo/cultivation', json={
            'species_id': 'bad', 'name': 'test'}).status_code == 404
        assert client.get('/api/v1/devices/demo/cultivation').json()['species_id'] == 'pothos'
        assert client.options('/api/v1/devices/demo/cultivation', headers={
            'Origin': 'http://localhost:5173', 'Access-Control-Request-Method': 'PUT'}).status_code == 200


@pytest.mark.parametrize('state,expected', [
    ('missing', 'check_substrate'), ('old', 'check_substrate'),
    ('low', 'refill_tank'), ('running', 'pump_running'), ('normal', 'consider_watering'),
])
def test_device_advice_uses_readings_without_percent_threshold(client, state, expected):
    client.put('/api/v1/devices/demo/cultivation', json={'species_id': 'pothos', 'name': 'demo'})
    if state != 'missing':
        measured = datetime.now(timezone.utc) - timedelta(hours=1 if state == 'old' else 0)
        assert client.post('/api/v1/readings', json={
            'device_id': 'demo', 'sample_id': str(uuid4()), 'soil_moisture': 20,
            'water_level': 'low' if state == 'low' else 'ok', 'pump_running': state == 'running',
            'source': 'simulated', 'measured_at': measured.isoformat()}).status_code == 200
    result = client.post('/api/v1/devices/demo/care-advice', json={
        'substrate_state': 'dry', 'current_pot_weight_g': 800,
        'drained_reference_weight_g': 950}).json()
    assert result['action'] == expected
    assert result['estimated_water_ml'] == (150 if state == 'normal' else None)
    assert result['automatic_control'] is False
    if state != 'missing':
        assert any('模擬' in m for m in result['messages'])


def test_saved_drainage_not_overridden(client):
    client.put('/api/v1/devices/demo/cultivation', json={
        'species_id': 'aloe-vera', 'name': 'demo', 'has_drainage': False})
    result = client.post('/api/v1/devices/demo/care-advice', json={'substrate_state': 'dry'}).json()
    assert result['estimated_water_ml'] is None
    assert any('改善排水' in m for m in result['messages'])
