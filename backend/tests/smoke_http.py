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
from urllib.request import urlopen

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
            print('HTTP smoke passed: 6 simulated readings stored and queried; OpenAPI available.')
        finally:
            server.should_exit = True
            worker.join(timeout=10)
            if worker.is_alive():
                raise RuntimeError('Server failed to stop')


if __name__ == '__main__':
    main()
