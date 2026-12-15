"""Offline smoke test on a synthetic blank image. Run from testing/integration with PYTHONPATH=."""
import hashlib
import json
import time

import numpy as np
from final_vision import Detector


def main():
    rgb = np.zeros((480,640,3), np.uint8)
    start = time.monotonic()
    worker = Detector('black box')
    try:
        for target in ('black box', 'blue bottle'):
            worker.target = target
            ready = time.monotonic()
            rows = worker.detect(rgb)
            print(json.dumps(dict(target=target, rgb_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),
                                  seconds_since_start=ready-start, request_seconds=time.monotonic()-ready,
                                  regions=rows)), flush=True)
    finally:
        worker.close()


if __name__ == '__main__':
    main()
