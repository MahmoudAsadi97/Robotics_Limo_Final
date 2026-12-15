# GPU allocation and compact text encoder comparison

Predeclared for the frozen Stanford checkpoint and the existing opset-16 FP16-enabled engine on limo003367. Load a fresh single-stream process per arm, pinned existing image, identical engine and eight public RGB/text cases. Original hybrid arm moves the full CLIP object to the GPU even though the visual path runs in TensorRT. Candidate arm exports and freezes only the batch-one encode_text computation on CPU; its TorchScript module loads on the GPU and uses the same tokenizer. Compare action horizons with the frozen earlier raw-text hybrid record, for all 24 steps, same image, mirrored flag and prompt. Require eight matching turn categories and maximum absolute difference ≤0.0001 in each native action unit vs the previous hybrid. CPU export additionally checks four different token sequences. This comparison checks consistency against an existing policy which itself has limited grounding.

Route TensorRT 8.5 IGpuAllocator requests through the installed PyTorch CUDA caching allocator in both measurement arms. The process first allocates an 8 MiB calibration block via that route and verifies it immediately appears in torch.cuda.memory_allocated. Release the block and clear that cached segment before resetting peak stats. Record CUDA-synchronized snapshots before/after model load, after each frame and after teardown. Peak allocated bytes cover visible simultaneous Torch+intercepted TRT allocations. Driver context, allocations bypassing either API, host RAM and system-wide unified RAM are outside the counter. Record reserved pool separately; do not sum two independent high-water marks. Keep allocation request counts, requested bytes, outstanding frees, resize calls, engine context requirement and allocator errors. Require all allocations released and zero callback errors. No performance timing claims are derived from instrumented calls. Compare two fresh processes per arm in reversed order and keep individual records, including failed attempts. No ROS, live sensors, controller, recording or networking.

**Change after first compact attempt.** The CPU-traced TorchScript export reproduced all four CPU embeddings exactly, but the first CUDA forward failed because the attention mask retained a CPU device. See compact-a-console.txt and the failed source hashes. Preserve this negative result. For the next attempt store only named tensors consumed by the CLIP text path, reconstruct the original Transformer and call the pinned original encode_text in eager mode. This resolves mask placement at execution time. Keep the same experimental inputs, parity thresholds, allocator and baseline. Publish only validated results for the second artifact. The traced binary is a diagnostic artifact, not a deployable profile.

**Secondary timing study.** Use the default runtime allocator in separate processes for wall-clock timing. Starting with decoded RGB in host RAM and a raw prompt, time preprocessing, prompt tokenization/encoding on a change, TensorRT, GPU→CPU action transfer and finite-output checks. Synchronize before and after each prediction. In the fixed block of eight cases the prompt changes in four and stays constant in four. Warm up two complete cycles, then measure ten cycles (40 hits and 40 misses per block); repeat in opposite arm order. CPU affinity 4–5 on the audited Jetson for each timed process. Excludes JPEG decoding, sensor transport, ROS, safety and physical commands. The 50% prompt-change mix is designed for measurement; real navigation will have a different hit rate. Timing is descriptive and short-run; shared host resources can affect tail latency.

## Reproduction on a compatible Jetson

Use the pinned sources, existing image and external artifact directory in [the model manifest](../../model_manifests/lelan.md). Inside the private CPU model environment run `python3 code/edge_benchmark/export_lelan_text.py --weights "$WEIGHTS" --sha256 "$CHECKPOINT_SHA256" --out "$NEW_TEXT_DIRECTORY"`. The result contains `text-manifest.json` and `clip_text_fp32.pth`. The latter requires the pinned CLIP implementation. The full raw-prompt deployment needs this encoder and the target-built TensorRT plan.

From the checkout set ARTIFACTS, LOCAL_GPU_IMAGE, ENGINE, ENGINE_SHA256, INPUTS (public prepared directory), REFERENCE (prior hybrid predictions.json) and REFERENCE_SHA256. For the original arm set TEXT_SOURCE to the full checkpoint and TEXT_SHA256 to its digest; for the compact arm use the extracted eager .pth and its digest. Ensure the source SHA in the text export report equals the engine build report's source-checkpoint SHA. Set STUDY_CPUSET to a verified available pair only if repeating the timing affinity here. Use new block names in a new private experiment directory.

```bash
code/edge_benchmark/run_hybrid_study.sh memory checkpoint legacy-locked-a "$OUTPUT_PARENT"
code/edge_benchmark/run_hybrid_study.sh memory clip-text-v1 compact-locked-a "$OUTPUT_PARENT"
code/edge_benchmark/run_hybrid_study.sh timing clip-text-v1 timing-clip-text-v1-a "$OUTPUT_PARENT"
```

Repeat both arms in reversed order and copy the successful export report to text-eager-manifest.json before running the [study summarizer](../../analysis/summarize_hybrid.py). In any new run, use correct TEXT_SOURCE/TEXT_SHA256 for each arm. The instrumented GPU allocator protects its callback accounting with a process-local lock. Primary blocks use the suffix locked-a/b; legacy-a is an engineering check before this lock was introduced. compact-a was the unsuccessful traced graph, and compact-eager-a exited after a stale .pt filename in a private wrapper. The validated compact run uses .pth. Both unsuccessful console logs were retained.

## Restore the exact measured hybrid source

The later concurrency change has source SHA-256 `6e54bab7b1c285756690c0f38a7c60e6919d1f8ba3850ef7b82b41aa60be548a`. The [measured-source patch](measured-hybrid.patch) converts a scratch copy of that revision to the hybrid source used for this study. From the repository root, run these commands to obtain and verify that one file. Use the other pins in [the source manifest](measured-source-sha256.txt) when reconstructing the full experiment.

```bash
experiment_dir=$(realpath PROJECT_RECOVERY/experiments/EXP_HYBRID_MEMORY_002)
scratch_dir=$(mktemp -d)
cp code/edge_benchmark/lelan_hybrid.py "$scratch_dir/lelan_hybrid.py"
(
    set -e
    cd "$scratch_dir"
    printf '%s  lelan_hybrid.py\n' 6e54bab7b1c285756690c0f38a7c60e6919d1f8ba3850ef7b82b41aa60be548a | sha256sum --check
    patch --batch --forward --fuzz=0 -p1 -i "$experiment_dir/measured-hybrid.patch"
    printf '%s  lelan_hybrid.py\n' 6288edfabf056fe8cc0a41e81e27a3d67598c8cece655ebeee0be21ebfe4771f | sha256sum --check
)
```

The scratch restoration passed byte-for-byte comparison with the preserved measured source on 11 December 2026. Timing rows in this experiment describe the restored revision. The later stream regression measured correctness only. [Concurrency result](../EXP_HYBRID_STREAM_003/procedure.md)
