"""Warm the existing report-only LeLaN runner before receiving the one RGB8 frame."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import time

FIXTURE_RGB = '58406e162401bc70212af83b77cda0de8401ba733278c2894048168cc7eed675'


def main(mode):
    previous = Path('/policy_006.py')
    if hashlib.sha256(previous.read_bytes()).hexdigest() != '104e302dc213ba06ec734f708395e577f5da49dee5cffdaffaa3edd316dda7c5':
        raise ValueError('prior report-only compute source changed')
    base = runpy.run_path(str(previous))
    base['check_isolation']()
    from PIL import Image
    import torch
    from lelan_baseline import STANFORD_CHECKPOINT_SHA256
    from lelan_hybrid import HybridPolicy

    torch.set_num_threads(2)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    started = time.monotonic_ns()
    model = HybridPolicy(Path('/text.pth'), base['TEXT_SHA'], Path('/engine.plan'), base['ENGINE_SHA'],
                         text_format='clip-text-v1')
    torch.cuda.synchronize()
    loaded = time.monotonic_ns()
    # Prime CUDA, TensorRT and the fixed prompt cache using an unrelated generated image.
    # This horizon is discarded. Only the subsequent pipe-bound input is reported.
    model.predict(Image.new('RGB', (640, 480), (0, 0, 0)), base['PROMPT'])
    torch.cuda.synchronize()
    ready = time.monotonic_ns()
    print(json.dumps(dict(event='policy_ready', experiment='EXP_SHADOW_014', mode=mode,
                          ready_monotonic_ns=ready, ready_unix_ns=time.time_ns(),
                          warmup='one generated black frame, discarded', prompt=base['PROMPT'],
                          load_and_hash_ms=(loaded-started)/1e6, synthetic_warmup_ms=(ready-loaded)/1e6)),
          file=sys.stderr, flush=True)
    payload = sys.stdin.buffer.read(base['FRAME_BYTES'])
    received = time.monotonic_ns()
    if len(payload) != base['FRAME_BYTES']:
        raise ValueError('expected one complete RGB8 frame')
    input_sha = hashlib.sha256(payload).hexdigest()
    if (input_sha == FIXTURE_RGB) != (mode == 'fixture'):
        raise ValueError('input digest does not match declared fixture/live source')
    start_wall, start_mono = time.time_ns(), time.monotonic_ns()
    rgb = Image.frombytes('RGB', (640, 480), payload)
    del payload
    actions = model.predict(rgb, base['PROMPT']).tolist()
    torch.cuda.synchronize()
    stop_mono, stop_wall = time.monotonic_ns(), time.time_ns()
    del rgb
    return dict(event='policy_prediction', experiment='EXP_SHADOW_014', mode=mode, prompt=base['PROMPT'],
                input_rgb_sha256=input_sha, input_shape=[480,640,3], units=['m/s','rad/s'], actions=actions,
                model='Stanford Mobiπ LeLaN, compact FP32 CLIP text / FP16-enabled TensorRT head',
                checkpoint_sha256=STANFORD_CHECKPOINT_SHA256, text_sha256=base['TEXT_SHA'], engine_sha256=base['ENGINE_SHA'],
                warmup_predictions_discarded=1, input_predictions_reported=1, ready_monotonic_ns=ready,
                rgb_read_complete_monotonic_ns=received, policy_started_monotonic_ns=start_mono,
                policy_finished_monotonic_ns=stop_mono, policy_started_unix_ns=start_wall, policy_finished_unix_ns=stop_wall,
                timing_ms=dict(load_and_hash=(loaded-started)/1e6, synthetic_warmup=(ready-loaded)/1e6,
                               prediction=(stop_mono-start_mono)/1e6))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('fixture','capture-approved'))
    mode = parser.parse_args().mode
    with os.fdopen(os.dup(1), 'w') as result:
        os.dup2(2, 1)
        print(json.dumps(main(mode), allow_nan=False), file=result, flush=True)
