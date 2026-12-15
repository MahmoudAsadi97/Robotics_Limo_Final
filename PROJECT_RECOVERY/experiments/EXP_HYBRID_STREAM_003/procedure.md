# EXP_HYBRID_STREAM_003 · concurrent callers on a fixed TensorRT stream

The hybrid policy owns one TensorRT execution context, GPU output buffer and cached prompt embedding. A call now acquires a per-instance lock, enters the stream captured by the TensorRT head and prepares inputs on that stream's device. The device-to-CPU copy completes inside the lock. The context manager restores the caller's CUDA stream on exit.

On the Jetson, construct the compact eager text encoder and existing FP16-enabled TensorRT head in one nondefault stream. Run serial reference predictions on public cases 0 and 4 (chair and oven). Start two Python threads with separate nondefault CUDA streams, one fixed image and prompt per thread, and a barrier before each of six rounds. Check that the bound and caller streams differ, every CPU horizon matches its serial reference, and each caller retains its original stream after prediction.

All 12 calls returned the same 24 × 2 FP32 action values as their respective serial reference, with maximum absolute error 0. The serial outputs for the two inputs differed. The test used the pinned, network-disabled, read-only NanoOWL image with compute-only GPU access, no robot sensors, ROS or motion interfaces. The runtime warned that memory-efficient attention was unavailable. [Full result, model hashes and code SHA-256](result.json) · [Runtime warning](console.txt) · [Previous source SHA-256](prior-source.sha256)

This is a concurrency correctness result. The study did not repeat the existing latency or throughput benchmark. Single-caller operation adds lock acquisition and stream selection. Callers sharing the same instance now wait for their turn.

To reproduce, restore the pinned assets from EXP_HYBRID_MEMORY_002, point ARTIFACTS to the directory containing the public inputs, upstream Python packages and exports/try2/lelan.fp16.plan, and set TEXT_SOURCE to the compact eager clip_text_fp32.pth. Run `bash PROJECT_RECOVERY/experiments/EXP_HYBRID_STREAM_003/run.sh` from the checkout. The runner mounts input assets and code read-only and writes the result to stdout. [Runner](run.sh) · [Concurrent check](check.py)
