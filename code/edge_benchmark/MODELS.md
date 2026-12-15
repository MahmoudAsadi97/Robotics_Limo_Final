# Running the model benchmarks

Run the commands from the branch root. The standard-library smoke adapter works without model dependencies. Each real model can use its own Python environment. Keep the model revision, dependency versions and input set with the measurements.

## YOLO26 detection

For the reference CPU run, the environment used Python 3.12, PyTorch 2.6.0+cpu, torchvision 0.21.0+cpu and ultralytics 8.4.0. On a Linux x86-64 workstation with Python 3.12, create a venv and run:

```sh
python3.12 -m venv .venv-yolo
.venv-yolo/bin/pip install --index-url https://download.pytorch.org/whl/cpu torch==2.6.0 torchvision==0.21.0
.venv-yolo/bin/pip install ultralytics==8.4.0
.venv-yolo/bin/python code/edge_benchmark/bench.py --kind yolo \
  --model /data/models/yolo26n.pt --inputs /data/test-images --device cpu \
  --hardware workstation --scope end-to-end --config yolo26n_fp32_cpu \
  --warmup 20 --runs 200 --output results/yolo.csv
```

On Jetson, select the PyTorch build for the installed JetPack using the [first-access checklist](../edge_deploy/README.md). Provide a local detection checkpoint or a compatible TensorRT engine for the device. Batch size is one, input size is 640 × 640, and confidence threshold is 0.5. In end-to-end scope, images start as decoded BGR frames. Timing covers resizing, inference, postprocessing and delivery of boxes to host memory. Use `--scope model-only` for the fused PyTorch forward pass with a preprocessed FP32 tensor already on the device. Engine files support the end-to-end path on CUDA.

### Reference CPU run

Two runs each used 20 warmups and 200 predictions of the same upstream sample image. At confidence 0.5 the detector returned one bus and four people. The runs averaged 78.48 and 69.05 ms, with p95 latencies of 146.87 and 98.29 ms. The second mean was 12.0% lower than the first, outside issue #27's 10% repeatability goal. This shared-cloud result exercises the benchmark and detector. The team dataset, device power settings, and Jetson measurements are still pending. [CSV](results/yolo26n_cloud_cpu_smoke.csv)

The image file was named `bus.jpg`. Runtime settings included `OMP_NUM_THREADS=2` and FP32 on x86-64 Linux. To reproduce the input, use these upstream artifacts and verify their SHA-256 values.

| Artifact | SHA-256 |
| --- | --- |
| [YOLO26n weights](https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n.pt) | `9b09cc8bf347f0fc8a5f7657480587f25db09b34bf33b0652110fb03a8ad4fef` |
| [Ultralytics sample image](https://raw.githubusercontent.com/ultralytics/ultralytics/main/ultralytics/assets/bus.jpg) | `c02019c4979c191eb739ddd944445ef408dad5679acab6fd520ef9d434bfbc63` |

## Moonshine Streaming Tiny

The speech adapter accepts local Hugging Face model files and 16 kHz mono WAVs. It measures one utterance at a time and supports FP32 and CUDA FP16. [Setup and test coverage](MOONSHINE.md)

## LightNav-0

The clip adapter uses the upstream Hugging Face backend and its VLN task. It expects a local checkpoint with its action decoder and a compatible LightNav installation. The inspected upstream revision declares Python 3.11 and PyTorch 2.9 or later. Set it up in its own environment using the upstream instructions. [LightNav at the inspected revision](https://github.com/lightrobo/LightNav-0/tree/3015508b70fb6e30bbd66701e94c9b916dcb8df8)

Group short clips by the target name, for example `clips/chair/01.mp4` or `clips/water_bottle/02.avi`. The parent directory supplies the target in the prompt “Go to the chair in front and stop.” File loading, decoding and subsampling with the upstream 4 fps stride rule happen before timing. Each timed prediction resets the episode, observes the preloaded frames, predicts waypoints and checks the ten decoded x/y/yaw triples. Use short clips that fit together in host memory. The resulting Hz measures offline clips per second. Closed-loop response rate requires a running server and ROS client.

```sh
python code/edge_benchmark/bench.py --kind lightnav --scope end-to-end \
  --model /data/checkpoints/LightNav-0 --inputs /data/clips --device cuda:0 \
  --config lightnav_hf_baseline --hardware gpu-host \
  --warmup 2 --runs 10 --output results/lightnav.csv
```

The clip decoder and episode handling were checked with a generated video and a test double for the predictor. Inference with the released LightNav weights is pending a compatible model environment and checkpoint.

## LeLaN on Jetson

Use the single-frame runner for an offline synchronized FP32/AMP comparison. It requires the resolved checkpoint SHA-256, pinned image cases and an existing GPU-capable PyTorch runtime. The measured outputs extend the public CPU bearing experiment to Jetson. [Weights and runnable commands](../../PROJECT_RECOVERY/model_manifests/lelan.md) · [Results and raw evidence](../../PROJECT_RECOVERY/benchmark_results/README.md)
