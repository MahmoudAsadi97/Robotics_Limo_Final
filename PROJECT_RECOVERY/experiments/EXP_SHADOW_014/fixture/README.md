# EXP_SHADOW_014 fixture evidence

The scanner rehearsal used the pinned classroom image with no scanner mapped. It exited after the expected missing-port diagnostic at 230400 baud and delivered zero scans. The raw diagnostic and JSON report were copied from the original rehearsal. [Scanner result](scan-result.json) · [Scanner stderr](scan.stderr)

The camera-only rehearsal produced one generated 640 × 480 RGB8 frame. A separate hardware-free camera-to-policy run sent the generated frame through the real Jetson GPU model after a discarded warm-up. It reported the 24-action horizon before the producer pipe closed. The preserved camera trace is an excerpt from the camera-only test. The combined run retained its checked input hash, first action and timing summary. Its complete action output and engine stderr were discarded after verification. [Camera trace](camera-stderr-excerpt.jsonl) · [Combined run measurements](camera-policy.json)

The CPU-only V4L2 stand-in exercised eight cases through the compiled single-frame C producer, including four failures that delivered zero RGB bytes. Its timestamps came from the stand-in. [Mock results](mock-results.json) · [Source hashes](source-sha256.json)

From `PROJECT_RECOVERY/experiments/EXP_SHADOW_014`, the following commands reproduce the three fixtures. On the Jetson, the generated camera-to-policy command needs the pinned model assets and existing GPU image. Each command prints only metadata and diagnostics. The scripts keep generated RGB data in memory.

```sh
bash scan.sh fixture
python3 -B fixture/mock_timing.py
python3 -B fixture/reproduce.py
```
