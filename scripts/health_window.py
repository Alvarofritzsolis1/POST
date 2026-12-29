"""Sample the local proxy during the writer freeze, without storing response bodies."""
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import sys
from time import monotonic, sleep


def sample(port, folder):
    down = None
    outage = 0.0
    failures = samples = 0
    parent = os.getppid()
    while folder.is_dir() and os.getppid() == parent:
        start = monotonic()
        conn = HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            conn.request("GET", "/api/v1/health")
            response = conn.getresponse()
            healthy = response.status == 200 and json.loads(response.read(4096)).get("status") == "ok"
        except (OSError, HTTPException, ValueError, AttributeError):
            healthy = False
        finally:
            conn.close()
        samples += 1
        if not healthy:
            failures += 1
            if down is None:
                down = start
        elif down is not None:
            outage += start - down
            down = None
        if (folder / "stop").exists():
            break
        sleep(0.5)
    if down is not None:
        outage += monotonic() - down
    print("GALANT_HEALTH", json.dumps(dict(samples=samples, failures=failures,
          observed_down_seconds=round(outage, 2), still_down=down is not None)))


if __name__ == "__main__":
    sample(int(sys.argv[1]), Path(sys.argv[2]))
