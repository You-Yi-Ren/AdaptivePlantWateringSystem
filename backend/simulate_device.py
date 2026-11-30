"""Send synthetic readings through the same HTTP API used by future hardware."""

import argparse
from datetime import datetime, timezone
import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


def main() -> None:
    parser = argparse.ArgumentParser(description='Simulated sensor uploads; no physical pump control.')
    parser.add_argument('--url', default='http://127.0.0.1:8000')
    parser.add_argument('--device-id', default='sim-plant-01')
    parser.add_argument('--count', type=int, default=6)
    parser.add_argument('--interval', type=float, default=1)
    args = parser.parse_args()
    if args.count < 1 or args.interval < 0:
        parser.error('count must be positive and interval must be nonnegative')
    # Normal, dry, and low-water measurements: these are data, not a control simulation.
    samples = [(55, 'ok'), (42, 'ok'), (28, 'ok'), (25, 'ok'), (22, 'ok'), (20, 'low')]
    for index in range(args.count):
        moisture, water = samples[index % len(samples)]
        payload = {
            'device_id': args.device_id, 'sample_id': str(uuid4()),
            'soil_moisture': moisture, 'water_level': water,
            'pump_running': False, 'source': 'simulated',
            'measured_at': datetime.now(timezone.utc).isoformat(),
        }
        request = Request(
            args.url.rstrip('/') + '/api/v1/readings',
            data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'},
            method='POST',
        )
        try:
            with urlopen(request, timeout=10) as response:
                result = json.load(response)
        except HTTPError as exc:
            parser.exit(1, f'API error {exc.code}: {exc.read().decode()}\n')
        except URLError as exc:
            parser.exit(1, f'Cannot reach API. Start the backend first: {exc.reason}\n')
        print(f"[{index + 1}/{args.count}] stored id={result['reading']['id']} moisture={moisture}% water={water}")
        if index + 1 < args.count:
            time.sleep(args.interval)


if __name__ == '__main__':
    main()
