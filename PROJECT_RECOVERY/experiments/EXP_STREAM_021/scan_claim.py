"""Claim only a current 021 live attempt using the frozen scanner identity and ownership checks."""
from source import HERE, named
exec(compile(named('scan_claim.py'), str(HERE/'scan_claim.py'), 'exec'))
