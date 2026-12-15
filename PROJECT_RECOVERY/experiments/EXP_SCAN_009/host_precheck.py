"""Use the verified scanner host checks with EXP_SCAN_009 supervision and scene evidence."""
import hashlib
import importlib.util
import math
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EXPERIMENT = 'EXP_SCAN_009'
REVIEWED = HERE.parent / 'EXP_SCAN_008'
GATE_HASH = '0e8a90d28976d0e822dd8005ec1234ecb7a7c32d29d233e9379031e1460498ca'
SUPERVISION = ('approved', 'present', 'area_clear', 'local_stop_reachable')
PLACEMENT = ('stationary', 'box_centered_ahead', 'wall_left')


def check_approval(record, proposal_hash):
    if record.get('experiment') != EXPERIMENT or record.get('proposal_sha256') != proposal_hash:
        raise ValueError('approval must name EXP_SCAN_009 and its current proposal')
    reply = record.get('supervisor_reply')
    if not isinstance(reply, str) or not reply.strip():
        raise ValueError('record the supervisor’s actual reply')
    facts = record.get('lead_attestation', {})
    if not isinstance(facts, dict) or not all(facts.get(k) is True for k in SUPERVISION + PLACEMENT):
        raise ValueError('confirm supervision, clear area, reachable stop, stationary robot, box ahead and wall on left')
    for key in ('box_distance_m', 'wall_distance_m'):
        metres = record.get(key)
        if metres is not None and (type(metres) not in (int, float) or not math.isfinite(metres) or metres <= 0):
            raise ValueError(f'{key} must be a positive finite distance in metres or null')


def make_gate():
    source = REVIEWED / 'host_precheck.py'
    if hashlib.sha256(source.read_bytes()).hexdigest() != GATE_HASH:
        raise ValueError('reviewed classroom scanner gate changed')
    spec = importlib.util.spec_from_file_location('classroom_scanner_gate', source)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    gate.HERE = HERE
    gate.EXPERIMENT = EXPERIMENT
    gate.check_approval = check_approval
    # Keep the original hardware, image, device-free fixture and fresh single-attempt checks.
    # Its base manifest already validates the 007 modules and sensor_health.py.
    verify_base_fixture = gate.check_fixture

    def check_fixture():
        outcome = verify_base_fixture()
        manifest = gate.read_json(HERE / 'fixture/verification.json')
        pins = manifest['source_sha256']
        for path in (source, REVIEWED / 'observe.py'):
            if pins.get(str(path.relative_to(ROOT))) != gate.sha(path):
                raise ValueError('fixture missing a reviewed input: ' + path.name)
        return outcome

    gate.check_fixture = check_fixture
    return gate


if __name__ == '__main__':
    try:
        sys.exit(make_gate().main())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
