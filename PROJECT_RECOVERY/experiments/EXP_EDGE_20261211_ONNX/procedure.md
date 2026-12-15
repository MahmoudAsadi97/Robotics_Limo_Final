# Exporting and checking the cached-instruction policy on Jetson

Use the runtime, public checkpoint and pinned dependencies in the [model manifest](../../model_manifests/lelan.md). One forward pass through the frozen CLIP encoder produces a 512-element FP32 embedding for the current instruction. The engine's two inputs are that embedding and the current normalized RGB tensor. Every new instruction requires a new embedding. A downstream controller receives a 24 × 2 horizon subject to the independent guard. This experiment runs on supplied arrays and has no ROS publisher.

**Export.** From a compatible environment with torch 2.2, torchvision, OpenAI CLIP, EfficientNet-PyTorch 0.7.1, ONNX 1.16 and the upstream LeLaN training module on PYTHONPATH, run the following. Choose a new output directory. All large artifacts live outside the repository. Use only a verified checkpoint digest.

```bash
export_dir="$ARTIFACTS/exports/jetson-opset16"
PYTHONPATH="$ARTIFACTS/lelan/train:$ARTIFACTS/clip:$ARTIFACTS/deps" \
python3 -B code/edge_benchmark/export_lelan_policy.py \
    --weights "$ARTIFACTS/lelan_finetuned.pth" --sha256 "$CHECKPOINT_SHA256" \
    --inputs "$ARTIFACTS/public" --out "$export_dir" --opset 16
```

The exporter strictly loads all weights and emits NumPy-compatible little-endian FP32 RGB and language buffers for each test case, the original CPU reference horizons, and a checked fixed-shape ONNX graph. FP32 CPU gradients are enabled only inside the visual head during export to obtain primitive attention operators from the eval-mode transformer. The wrapper's outputs must match the upstream eager path across all eight test cases.

**Build.** Use the local TensorRT 8.5.2 `trtexec` binary. Record its full output. The workspace budget for tactic selection was 128 MiB. Build an engine on the destination using its own hardware and library versions.

```bash
trtexec --onnx="$export_dir/lelan.onnx" --saveEngine="$export_dir/lelan.fp16.plan" \
    --fp16 --noTF32 --memPoolSize=workspace:128 --avgTiming=1 --buildOnly
```

**Parity and timing.** Use a compatible CUDA Python runtime with torch, TensorRT 8.x and the upstream modules on PYTHONPATH. Each invocation writes to a new run directory. The following two commands use the same validated raw RGB tensors and the same FP32 embeddings. Both scopes exclude encoding text, copying inputs and preprocessing. Both synchronize on every prediction. Determine the engine digest independently on the robot which built it.

```bash
engine_hash=$(sha256sum "$export_dir/lelan.fp16.plan" | cut -d' ' -f1)
python3 -B code/edge_benchmark/lelan_trt.py --runtime torch --model "$ARTIFACTS/lelan_finetuned.pth" \
    --sha256 "$CHECKPOINT_SHA256" --inputs "$export_dir" --out "$export_dir/eager-a"
python3 -B code/edge_benchmark/lelan_trt.py --runtime trt --model "$export_dir/lelan.fp16.plan" \
    --sha256 "$engine_hash" --inputs "$export_dir" --out "$export_dir/engine-a"
```

The earlier full-policy benchmark recomputes CLIP per prediction. That timing scope is reported separately. For production integration, compare a regenerated engine against a fixed set of recorded LIMO frames and complete held-out trajectories. For INT8, use approved demonstration frames and representative prompt embeddings from training/calibration trajectories only. Preserve an untouched test set. Random `trtexec` dynamic ranges cannot justify a task-accuracy claim.

**Raw-text integration.** The offline hybrid runtime accepts a decoded RGB image and an instruction string. It encodes the string on the Jetson, recomputes when the instruction changes, calls the engine, copies the horizon to CPU and rejects nonfinite output. Run it in the same environment after building and checking the plan.

```bash
python3 -B code/edge_benchmark/lelan_hybrid.py --checkpoint "$ARTIFACTS/lelan_finetuned.pth" \
    --checkpoint-sha256 "$CHECKPOINT_SHA256" --engine "$export_dir/lelan.fp16.plan" \
    --engine-sha256 "$engine_hash" --inputs "$ARTIFACTS/public" --out "$export_dir/hybrid-public"
python3 -B code/edge_benchmark/compare_lelan_blocks.py PROJECT_RECOVERY/experiments/EXP_EDGE_20261211_ONNX/blocks
```
