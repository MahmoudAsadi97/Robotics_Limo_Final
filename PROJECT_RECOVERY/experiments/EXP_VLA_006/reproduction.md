# Reproducing the software rehearsal

Run from the private project checkout on a Jetson with the pinned artifacts in the [model manifest](../../model_manifests/lelan.md). The hardware-free fixture generates a JPEG in RAM, decodes it through the same color path, validates a fixed RGB digest, closes the producer, and hands the RGB bytes to the model through a private local pipe. All command predictions go only to a JSON report. Standard diagnostic logs and hashes allow verification without storing images.

Set `ARTIFACTS` to the verified offline bundle containing `exports/try2/lelan.fp16.plan`, the LeLaN and CLIP sources and their dependencies. Set `TEXT_SOURCE` to the compact eager text artifact. On the observed Jetson those paths were `/home/student/limo-edge-artifacts.vaDkd2GH` and `/home/student/.local/share/limo-hybrid-profile.vwga5JqU/text-eager/clip_text_fp32.pth`. Source and model hashes are in the [full fixture record](fixture/result.json). Use a new result directory for each software rehearsal.

```bash
exp=PROJECT_RECOVERY/experiments/EXP_VLA_006
python3 -B "$exp/run_stages.py" fixture "$exp/fixture-reproduction-1"
```

The camera stage has a four-second buffer wait, a hard local deadline and disabled Docker output logging. Its stdout is reserved for the in-memory RGB pipe. The compute container checks its device allowlist, validates the byte count and artifact hashes, and emits one prediction report. Both stages have separate private networking and no chassis interface. The live attempt is closed. [Transfer failure tests](frame_mock_result.json) · [Compute input tests](compute-checks.json)
