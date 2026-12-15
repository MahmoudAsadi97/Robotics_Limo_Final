# On-device language-policy measurements

On 11 December 2026, `limo003367` ran the frozen Mobiπ LeLaN checkpoint on its Jetson Orin Nano GPU. The two photographs, four object prompts and mirrored versions constitute eight test cases. The policy emitted finite 24-step forward and angular velocity predictions in all cases. With either precision, the first turn pointed toward the annotated target in **4 of 8 cases**. This measures a bearing on a still photograph. The system needs held-out physical trials to establish target selection, arrival, collision and intervention rates. [Raw blocks](../experiments/EXP_EDGE_20261211_LELAN/blocks) · [Procedure](../experiments/EXP_EDGE_20261211_LELAN/procedure.md)

| Timing scope | Precision | Calls | Mean ms | Median ms | P95 ms | Hz | Peak PyTorch allocation MB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Model, prepared GPU inputs | FP32 | 160 | 51.06 | 50.61 | 54.34 | 19.59 | 735.44 |
| Model, prepared GPU inputs | FP16 autocast | 160 | 46.84 | 46.56 | 48.69 | 21.35 | 867.93 |
| Decoded RGB, instruction to CPU actions | FP32 | 160 | 58.26 | 58.13 | 60.79 | 17.17 | 731.22 |
| Decoded RGB, instruction to CPU actions | FP16 autocast | 160 | 53.82 | 53.82 | 57.11 | 18.58 | 863.71 |

Each cell pools two fresh-process runs of 80 predictions on the same inputs. Each process warmed up 16 calls after the eight correctness checks. AMP retained all eight FP32 bearing categories. The largest absolute change across the 192 pairs per comparison was 0.000290 m/s and 0.001189 rad/s. First-action mean absolute errors were 0.000083 m/s and 0.000151 rad/s. Minimum horizon cosine similarity was 0.999987. These eight cases pass the earlier numerical targets in design decision D8, whose recorded-frame and held-out trajectory coverage still needs to be collected. Autocast reduced mean model latency by 8.3% and increased peak PyTorch allocation by 132.49 MB, consistent with temporary casting or cached converted weights. Both variants load the same 453,508,920-byte checkpoint. Initialization, per-call timing and reserved allocator memory are preserved per run. [Comparison](../experiments/EXP_EDGE_20261211_LELAN/comparison.json) · [Reproduce the model and inputs](../model_manifests/lelan.md)

The local PyTorch 2.2.0 image uses CUDA 11.4 and cuDNN 8.6. TF32 was disabled. The host reported the 15 W configured profile. Across 376 half-second samples spanning initialization, warm-up, timing and teardown, tegrastats recorded whole-system RAM of 3,080–6,135 MB, GPU temperature of 52.38–56.84 °C, and CPU temperature of 54.44–58.66 °C. Sampled GPU activity reached 97%. The process allocator metric omits CUDA context and other drivers. These short blocks provide no sustained thermal-throttling characterization. This tegrastats output lacked an input power rail reading. [Raw console and telemetry](../experiments/EXP_EDGE_20261211_LELAN/logs)

## Archived LIMO camera replay

In a separate FP32 replay, the first predicted action was forward-left on **all eight** archived cup frames, including a frame labeled absent. Of seven frames labeled present, only the frame labeled left agreed with the simple initial-turn test. The two frames from the later visible-cup series both carried center labels. Some earlier archived labels have uncertain visibility. This diagnostic can identify an unwanted command on an absent target. It cannot establish a rate of robot navigation failure. Preserve a target-validity check and independent LiDAR veto before any physical integration. [Saved horizons, image hashes and source members](../experiments/EXP_EDGE_20261211_LELAN/historical-cup/predictions.json)

## Recompute

```bash
python3 -B code/edge_benchmark/compare_lelan_blocks.py PROJECT_RECOVERY/experiments/EXP_EDGE_20261211_LELAN/blocks
```

This table describes the external Mobiπ checkpoint. The original authors' weights, team demonstration fine-tune and matched physical outcomes remain pending. A candidate deployment can be chosen after those comparisons.

## TensorRT visual action head

With the **same cached FP32 instruction embeddings and the same normalized RGB tensors already on the GPU**, the FP16-enabled TensorRT head averaged **5.82 ms** against **30.59 ms** for the PyTorch FP32 head. The ratio of the two means was 5.25. P95 fell from 32.42 ms to 6.08 ms. Serial head throughput increased from 32.69 to 171.75 Hz. Each backend was measured in two fresh-process blocks of 80 synchronized predictions after 16 warm-ups. These numbers exclude CLIP text encoding, image preparation, ROS and robot control. [Matched head timings and numerical comparison](../experiments/EXP_EDGE_20261211_ONNX/comparison.json) · [Raw heads](../experiments/EXP_EDGE_20261211_ONNX/blocks)

Both backends matched four of eight expected target bearings. Every TensorRT bearing matched the PyTorch GPU reference. First-action mean absolute differences were 0.000178 m/s and 0.000747 rad/s. A separate end-to-end software replay received decoded RGB and raw target strings, encoded four distinct prompts on the Jetson and reused the right embedding on four repeated prompts. All eight first-turn classifications matched the full FP32 policy. Maximum full-horizon differences were 0.001089 m/s and 0.004735 rad/s. End-to-end hybrid timing on held-out LIMO trials remains open. [Hybrid replay](../experiments/EXP_EDGE_20261211_ONNX/hybrid-public)

TensorRT 8.5.2 rejected the first opset 17 export at LayerNormalization. Exporting opset 16 decomposed the operation and produced a graph the installed parser accepted. The engine built in 222.85 s and occupied 54,315,010 bytes. This is the visual head artifact. The hybrid also requires the text encoder weights. The builder reported FP16 subnormal conversions, which motivated replaying the complete action horizon. The device reports fast INT8 support. A calibrated INT8 task comparison awaits representative training-set observations and prompt embeddings. [Build, failure and replay records](../experiments/EXP_EDGE_20261211_ONNX) · [Recovery procedure](../experiments/EXP_EDGE_20261211_ONNX/procedure.md)
