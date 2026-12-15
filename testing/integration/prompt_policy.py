"""Supply the operator's prompt to the existing isolated single-frame GPU worker."""
import json
import os
import sys
import compute

if __name__ == '__main__':
    compute.PROMPT = sys.argv[1]
    with os.fdopen(os.dup(1), 'w') as stream:
        os.dup2(2, 1)
        result = compute.main()
        result['experiment'] = 'EXP_INTEGRATION_025'
        print(json.dumps(result, allow_nan=False), file=stream, flush=True)
