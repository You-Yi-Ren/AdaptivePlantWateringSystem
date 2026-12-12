"""Run the real HTTP server and simulator against an isolated temporary database."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import threading
from tempfile import TemporaryDirectory
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

import uvicorn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.main import create_app


def main():
    with TemporaryDirectory() as folder:
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        base = f'http://127.0.0.1:{port}'
        server = uvicorn.Server(uvicorn.Config(
            create_app(Path(folder) / 'smoke.db'), host='127.0.0.1', port=port,
            log_level='error',
        ))
        worker = threading.Thread(target=server.run, daemon=True)
        worker.start()
        try:
            for _ in range(50):
                if not worker.is_alive():
                    raise RuntimeError('Server exited before becoming ready')
                try:
                    with urlopen(base + '/health', timeout=1) as response:
                        assert json.load(response)['status'] == 'ok'
                    break
                except (URLError, TimeoutError):
                    time.sleep(0.1)
            else:
                raise RuntimeError('Server did not become ready')
            subprocess.run(
                [sys.executable, 'backend/simulate_device.py', '--url', base,
                 '--count', '6', '--interval', '0'], cwd=ROOT, check=True, timeout=30,
            )
            with urlopen(base + '/api/v1/devices/sim-plant-01/readings') as response:
                history = json.load(response)['items']
            assert len(history) == 6
            assert all(row['source'] == 'simulated' for row in history)
            with urlopen(base + '/api/v1/devices/sim-plant-01/readings/latest') as response:
                latest = json.load(response)
            assert latest['soil_moisture'] == 20
            assert latest['water_level'] == 'low'
            assert latest['pump_running'] is False
            with urlopen(base + '/openapi.json') as response:
                assert '/api/v1/readings' in json.load(response)['paths']
            with urlopen(base + '/api/v1/plant-catalog') as response:
                assert len(json.load(response)) == 5
            request = Request(base + '/api/v1/plant-catalog/pothos/advice',
                              data=json.dumps({'substrate_state': 'top_dry',
                                               'current_pot_weight_g': 800,
                                               'drained_reference_weight_g': 950}).encode(),
                              headers={'Content-Type': 'application/json'}, method='POST')
            with urlopen(request) as response:
                advice = json.load(response)
                assert advice['estimated_water_ml'] == 150
                assert advice['automatic_control'] is False
            def call(path, method='GET', payload=None):
                request = Request(base + path, method=method,
                                  data=None if payload is None else json.dumps(payload).encode(),
                                  headers={'Content-Type': 'application/json'})
                with urlopen(request, timeout=5) as response:
                    return json.load(response)

            # Exercise selection, persistence and device safeguards across real HTTP.
            profile_path = '/api/v1/devices/sim-plant-01/cultivation'
            saved = call(profile_path, 'PUT', {'species_id': 'pothos', 'name': 'HTTP demo'})
            assert saved['pot_diameter_cm'] is None  # Pot size is not decided yet.
            assert call(profile_path) == saved
            context = {'substrate_state': 'top_dry', 'current_pot_weight_g': 800,
                       'drained_reference_weight_g': 950}
            device_advice = call('/api/v1/devices/sim-plant-01/care-advice', 'POST', context)
            assert device_advice['action'] == 'refill_tank'
            assert device_advice['estimated_water_ml'] is None
            assert device_advice['automatic_control'] is False
            aloe = call('/api/v1/plant-catalog/aloe-vera/advice', 'POST', context)
            assert aloe['action'] == 'wait'
            assert aloe['estimated_water_ml'] is None
            no_weights = call('/api/v1/plant-catalog/pothos/advice', 'POST',
                              {'substrate_state': 'dry'})
            assert no_weights['estimated_water_ml'] is None
            print('HTTP smoke passed: 6 simulated readings stored and queried; OpenAPI available.')
            print('Catalog HTTP smoke passed: 5 species; weight-based advisory estimate 150 mL.')
            print('Care flow passed: profile saved/read, unset pot size, low-water guard, species-specific trigger, missing weights.')
        finally:
            server.should_exit = True
            worker.join(timeout=10)
            if worker.is_alive():
                raise RuntimeError('Server failed to stop')


if __name__ == '__main__':
    main()
