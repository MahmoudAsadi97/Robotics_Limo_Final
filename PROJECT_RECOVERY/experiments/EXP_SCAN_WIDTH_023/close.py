"""Record post-run scanner and chassis ownership without opening either device."""
import json
from pathlib import Path
import sys
from scan_claim import inspect_host

if __name__ == '__main__':
    check = inspect_host()
    record = {key: check[key] for key in ('passed', 'checks', 'checked_utc', 'host')}
    with (Path(sys.argv[1]) / 'postcheck.json').open('x') as out:
        json.dump(record, out, indent=2)
        out.write('\n')
    print(json.dumps(record))
    sys.exit(0 if check['passed'] else 1)
