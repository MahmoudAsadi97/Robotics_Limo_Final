# Edge deployment and evaluation: decision record

Scope: Person B's part of LIMO-NAV (Jetson deployment, optimization, benchmarking, evaluation).
Last updated: 2026-12-03. Status: decisions D4, D5, D7 and D8 are final for planning; D1, D2, D6 and D9 need team agreement; every number marked "to measure" is a plan, not a result.

Each decision lists the options considered, the choice, the reason, and the short answer to "why not X?". Sources are numbered and listed at the end. A dagger (†) marks a source that was only read as a search summary and must be reopened before it is cited in the report or presentation.

## 0. Facts to confirm on the robot first

Several decisions depend on what the LIMO Pro actually runs. AgileX documents two different software images for the Orin Nano LIMO: Ubuntu 20.04 with ROS 2 Foxy [1] and Ubuntu 22.04 with ROS 2 Humble [2]. The manuals do not state the JetPack version.

| Question | Command | Why it matters |
|---|---|---|
| JetPack / L4T version | `cat /etc/nv_tegra_release` | Fixes the CUDA, TensorRT and PyTorch versions (table in D6) |
| Ubuntu and ROS 2 version | `lsb_release -a`, `echo $ROS_DISTRO` | Foxy means Python 3.8, Humble means Python 3.10 |
| TensorRT version | `dpkg -l \| grep tensorrt` | 8.5 and 10.3 differ in INT8 support and normalization layers |
| Memory and storage | `free -h`, `df -h` | 8 GB is shared between CPU and GPU |
| Power modes available | `sudo nvpmodel -q` | Benchmarks must state the mode |
| Topic names | `ros2 topic list` | RGB topic name is not documented in text |

Until this is checked, the working assumption is the Foxy image: Ubuntu 20.04, which implies JetPack 5.1.x, TensorRT 8.5.2, CUDA 11.4 and Python 3.8 [3].

## D1. Model, seen from the edge side

The model choice belongs to Person A. This section records whether each candidate can run on an 8 GB Orin Nano, because the proposal lists on-device memory and speed as selection criteria.

**Choice: LeLaN remains the primary candidate.**

Reasons:
- It takes a text prompt and an RGB image and outputs linear and angular velocities directly, which is exactly the interface in the proposal [4].
- It is small: about 25 million parameters in the policy (estimated from the layer definitions in the source code; to measure), plus a frozen CLIP ViT-B/32 text encoder [4].
- Inference is a single forward pass. There is no diffusion sampler at inference; a diffusion model is used only as a teacher during training of one variant [4].
- The authors report 0.054 s per action on a Jetson Orin AGX [5]. No Orin Nano figure is published, so our benchmark is new information.

| Alternative | Size | Takes text | Outputs driving commands | Why not |
|---|---|---|---|---|
| ViNT | 31M [6] | No, goal image | Yes, waypoints | No language input; needs a goal image or a topological map. Kept as fallback only. |
| NoMaD | 19M [7] | No | Yes, 10 diffusion steps | No language input; the sampler loop multiplies latency and complicates TensorRT export. |
| GNM | not found | No, goal image | Yes | No language input. |
| OmniVLA-edge | 50M [8] | Yes | Yes | The strongest small alternative: 0.60 success against 0.43 for LeLaN in the OmniVLA paper's language-conditioned test [8]. Newer, larger, and with no published Jetson timing. See open question Q1. |
| OmniVLA | 7.5B [8] | Yes | Yes | Shown running on an off-board RTX 4090; does not fit 8 GB. |
| OpenVLA | 7B [9] | Yes | No, 7-DoF arm | Needs 15 to 17 GB in bf16, 7 GB even at 4-bit [9]; trained for manipulation. |
| NaVILA, Uni-NaVid | 7B to 8B [10][11] | Yes | Discrete or text actions | About 1 FPS on an RTX 4090 (NaVILA) and 5 Hz on an A100 (Uni-NaVid); not edge models. |
| pi0 | not found | Yes | No, manipulation | Needs more than 8 GB of GPU memory for inference [12]. |
| SmolVLA | about 450M [13] | Yes | No, arm actions | Memory would fit, but there are no navigation weights. Adapted to navigation in the OmniVLA paper it reached 0.10 success [8]. |
| Open-vocabulary detector plus visual servo (NanoOWL, YOLO-World) | detector only | Yes | Controller written by hand | Feasible on Jetson, but it is not a learned vision-language-action policy, which the assignment requires. In the LeLaN paper a detector-plus-depth baseline scored 0.67 against 0.89 [5]. A useful baseline if time allows. |
| CoW, VLFM | several models | Yes | Through mapping and a planner | Built for exploration with depth maps and pose; exploration is outside our scope. |

Known weaknesses of LeLaN to state openly: the authors say it cannot tell apart two copies of the same object, that collision avoidance remains hard, and that the reach rate is "not sufficient for practical use" [5]. Our LiDAR safety layer addresses the second point.

## D2. Which LeLaN variant to deploy

The repository contains two variants [4]:

| Variant | Input | Extra |
|---|---|---|
| `lelan` | one 224x224 RGB frame | none |
| `lelan_col` | one 224x224 frame plus two 96x96 frames (current and about 1 s old) | collision avoidance distilled from NoMaD, EfficientNet-B0 history encoder |

**Choice: export and benchmark both; start with `lelan`.** It has the simplest graph and no frame buffer. In the paper the collision-aware variant scored 0.60 with obstacles against 0.13 without the collision loss [5], so `lelan_col` may navigate better in a cluttered course, at a higher compute cost. The benchmark will give the cost; Person A's validation gives the benefit. Final choice with Person A.

## D3. Text encoder

**Choice: compute the CLIP text embedding once per instruction, keep it fixed during the run, and do not export CLIP to TensorRT.**

- The text encoder is frozen and the vision network takes the text feature as an input, so the embedding is constant for a given prompt [4]. This is lossless.
- The authors' standalone script recomputes it on every camera frame because of a flag that is never set [4]. Fixing this is the first optimization and costs nothing.
- CLIP is the largest part of the checkpoint. After the embedding is computed, the text encoder can be released from memory. Memory before and after: to measure.

Why not export CLIP too? It runs once per command, so its speed does not affect the control loop.
Why not run it every frame, as the original code does? It adds latency and gives an identical result.

## D4. Inference runtime

**Choice: PyTorch to ONNX to a native TensorRT engine, built on the Orin Nano. PyTorch FP32 on the same device is the baseline.**

| Option | Why not |
|---|---|
| PyTorch FP32 | Kept as the reference. 2.4x slower than TensorRT FP32 and 4.7x slower than TensorRT FP16 on an Orin Nano in a published CNN test [14]. |
| PyTorch `.half()` or autocast | No gain in the same test: 29.5 to 29.8 ms against 28.9 to 29.2 ms for FP32 [14]. |
| TorchScript | Deprecated in favour of `torch.export` [15]†. |
| `torch.compile` | Failed on an Orin Nano for lack of a Triton package; no confirmed fix [16]. |
| Torch-TensorRT | Maintained, but an extra dependency whose documented Jetson wheels target JetPack 6.2 [17]. |
| torch2trt | Limited operator coverage by its own README; last commit May 2024 [18]. |
| ONNX Runtime with TensorRT provider | Unclear wheel availability on Jetson; official page only points to the Jetson Zoo [19]. Adds a layer on top of the same TensorRT. |
| Triton | A model server; unnecessary overhead for one model on one robot [20]†. |
| OpenVINO | Targets Intel CPUs, GPUs and NPUs, not the Jetson GPU [21]†. |
| TFLite, ExecuTorch, TVM | No confirmed support for the Jetson GPU on our JetPack [22]†. |

Consequences to accept:
- An engine only runs on the device type and TensorRT version that built it [23]†, so the build step runs on the robot and is scripted.
- The model's `forward` dispatches on a string argument, so export needs a small wrapper module [4].
- At run time the control node needs only TensorRT (shipped with JetPack) and the cached text embedding. PyTorch is needed on the robot only for the baseline measurement and for encoding the prompt.

## D5. Precision

**Choice: three configurations, FP32 baseline, FP16 as the deployed target, INT8 as an optional measured experiment.**

Why FP16 is the target:
- About 2x over TensorRT FP32 on Orin Nano for CNNs [14][24].
- Accuracy cost is small in published tests: mAP change of 0.002 to 0.005 on detection [14].
- One line to enable, no calibration data.

Known FP16 risk: layer normalization after self-attention can overflow in FP16; TensorRT prints a warning for it and recommends a recent ONNX opset or forcing those layers to FP32 [25]. LeLaN has a 4-layer transformer after the image encoder [4]. Also, for small transformers FP16 has been measured slower than FP32 [26], so the gain must be measured, not assumed. The equivalence check in D8 exists for this reason.

Why INT8 is not the default:
- The Orin Nano has no DLA cores [27], so INT8 runs on the same GPU as FP16. Published results on this board show little gain: 6.07 to 6.25 ms against 6.16 to 6.18 ms in one study [14], 3.49 against 4.43 ms in a community test [24], and about 3% for a ViT measured by NVIDIA staff [28].
- It costs more accuracy: mAP change of 0.021 to 0.039 in the same study [14]. EfficientNet-B0, the backbone of the `lelan_col` history encoder, dropped from 76.85 to 72.06 top-1 with the best post-training method and to 22.30 with a poor calibrator [29].
- Our output is a continuous velocity, not a class. Regression heads are reported to degrade more under full quantization [30]†. There is no published evidence for navigation policies specifically.
- Tooling is in transition: the calibrator API is deprecated from TensorRT 10.1 [31] and NVIDIA's quantization toolkit has moved to a new project [32]. On JetPack 5 (TensorRT 8.5.2) the calibrator API is still the current one, so the experiment is possible there.

If INT8 is attempted: entropy calibration on about 500 recorded frames from the training split [33], then the same equivalence and task checks as FP16.

Why not pruning or distillation? TensorRT only accelerates one specific sparsity pattern with reported gains of a few percent [34]†, and both need a retraining pipeline that the project timeline does not cover.
Why not a lower input resolution? The model was trained at 224x224; changing it requires retraining and revalidation.

## D6. Software environment on the Jetson

| JetPack | Ubuntu | Python | CUDA | TensorRT | PyTorch wheels | Natural ROS 2 |
|---|---|---|---|---|---|---|
| 5.1.x | 20.04 | 3.8 | 11.4 | 8.5.2 | 2.1.0 (and older) | Foxy |
| 6.0 | 22.04 | 3.10 | 12.2 | 8.6.2 | 2.3 to 2.5 | Humble |
| 6.1 / 6.2 | 22.04 | 3.10 | 12.6 | 10.3.0 | 2.5 to 2.8 | Humble |

Sources: [3][35]. Python versions are inferred from the wheel tags.

**Choice: keep the image the robot has and install natively. Do not reflash.**

- PyTorch comes from NVIDIA's Jetson wheels [35]; the generic `pip install torch` gives a CPU-only build on this architecture [36]†. torchvision must match the torch version and is built from source on JetPack 5 [37].
- Native install keeps one Python interpreter for `rclpy`, PyTorch and TensorRT, so one ROS 2 node can import all three.
- All code is written to run on Python 3.8 so that it works on either image.

Why not reflash to JetPack 6.2 (newer TensorRT, 25 W "Super" mode [38])? It wipes the AgileX image with its drivers and workspace, and the rest of the team builds on that image. Reconsider only if the factory stack blocks the export.
Why not Docker? Images must match the host L4T version, are several GB each, and ROS inside the container is source-built [39]. It stays as the fallback if native installation conflicts with the factory packages.

Risk: LeLaN's environment file pins torch 2.2.0 on Python 3.8.5 [4]; the nearest NVIDIA wheel for JetPack 5 is 2.1.0. Loading and running the checkpoint under 2.1.0: to test.

## D7. Benchmark protocol

**Choice: the protocol below, the same for every configuration.** It follows a published Orin Nano study [14] and MLPerf's single-stream scenario [40].

- Fixed power mode, stated in the results (`nvpmodel`), with clocks locked (`jetson_clocks`) and the fan on. Device at thermal steady state before each run.
- Batch size 1, one query after another, input preloaded.
- Warm-up of 50 inferences, discarded. Then at least 1000 timed inferences.
- GPU work synchronized before each timestamp. Without this PyTorch timings are wrong [41].
- Reported: mean, median, p95, p99 latency (ms), standard deviation, and frequency (Hz).
- Two scopes, reported separately: model only, and end to end (image resize and normalization, inference, conversion to a velocity command). In the reference study the model-only speedup was 4.7x but end to end it was 2.5 to 2.7x [14].
- Model size: checkpoint, ONNX file and engine file on disk, plus parameter count.
- Memory: the Jetson has one memory pool shared by CPU and GPU and `nvidia-smi` does not report usage on it [42]. Three numbers are reported and labelled: peak PyTorch allocation (PyTorch runs only), process memory, and system RAM difference between idle and inference from `tegrastats`.
- Module power from `tegrastats` as supporting information.

Why p95 and not only the mean? A control loop is limited by its slow cycles, not its average one. The proposal specifies p95; MLPerf uses p90 [40]; both are reported from the same data.
Why not `trtexec` alone? Its GPU compute time excludes host-device transfers and preprocessing [24], and it cannot time the PyTorch baseline. It is used as a cross-check.

Target rate: the authors' deployment publishes commands on a 10 Hz timer and their robot configuration uses a 4 Hz frame rate [4]. Requirement set for this project: end-to-end p95 latency under 100 ms (10 Hz); under 250 ms (4 Hz) is the minimum acceptable.

## D8. Checking that the optimized model is still the same model

**Choice: two checks after every conversion, against PyTorch FP32 on the same inputs.**

1. Numerical: maximum absolute difference and cosine similarity of the 24 predicted velocity pairs, on a few hundred recorded frames.
2. Task level: difference in the first commanded velocity pair, in m/s and rad/s, on the held-out trajectories, and the offline validation metric Person A uses.

No standard tolerance exists for FP16 [43]†. The acceptance thresholds are ours and are fixed before measuring: mean absolute difference below 0.01 m/s and 0.02 rad/s on the first action. If a configuration fails, the offending layers are kept in FP32 and the check is repeated.

## D9. Navigation evaluation

Proposed definitions, to be agreed by the team before any trial is run [44]:

| Term | Definition |
|---|---|
| Trial | One start pose, one instruction, one object layout with at least one distractor object |
| End of trial | Robot stops near an object, time limit reached, collision, or operator takes over |
| Target selection correct | The first object the robot comes within the success radius of is the named one |
| Navigation success | Target selection correct, within the time limit, no collision, no operator takeover |
| Success radius | 0.3 m from the object (LeLaN used 0.2 m [5]; a common default is twice the robot's width [45]) |
| Safety intervention | The LiDAR layer overrode or stopped the policy command; counted per trial and per metre |
| Collision | Any contact with an object or wall |

**Choice: paired design.** Every configuration (pretrained, fine-tuned, fine-tuned plus FP16) runs the same list of start poses, targets and layouts, in interleaved order.

**Choice: report counts with Wilson 95% confidence intervals, not bare percentages** [46]†.

What the numbers can support:

| Result | 95% interval |
|---|---|
| 12 of 20 (60%) | 39% to 78% |
| 16 of 20 (80%) | 58% to 92% |
| 18 of 30 (60%) | 42% to 75% |
| 24 of 30 (80%) | 63% to 91% |

Separating 60% from 80% with independent runs takes about 82 trials per configuration. With the paired design and an exact McNemar test on the trials where two configurations disagree, fewer are needed [47]†. Planned minimum: 30 paired trials per configuration; differences smaller than the intervals are reported as inconclusive.

Why not SPL as the main metric [45]? It needs the shortest-path length and the travelled path for each trial. It will be reported if odometry logging is reliable; success rate with intervals stays primary.
Why compare FP16 against FP32 on the robot at all, if D8 already shows equal outputs? D8 shows the outputs match frame by frame; the robot trials show that the faster loop does not change behaviour.

## Open questions for the team

- Q1. OmniVLA-edge scored higher than LeLaN in its own paper and is 50M parameters. Does Person A want to evaluate it as a second candidate? From the edge side it can be benchmarked with the same harness.
- Q2. Which LeLaN variant will be fine-tuned (D2)?
- Q3. The LeLaN deployment code is ROS 1 and its camera option always selects a spherical-camera preprocessing path [4]. Who ports the node to ROS 2, and can the benchmark share its preprocessing code?
- Q4. Agreement on the definitions and the trial list in D9.
- Q5. Results of the checks in section 0.

## Sources

1. AgileX, LIMO Pro ROS 2 Foxy user manual: https://github.com/agilexrobotics/limo_pro_doc
2. AgileX, LIMO ROS 2 Humble Jetson manual: https://github.com/agilexrobotics/limo_ros2_doc/blob/master/LIMO-ROS2-humble-jetson.md
3. NVIDIA JetPack release notes (5.1.1, 5.1.2, 6.0, 6.1, 6.2): https://docs.nvidia.com/jetson/jetpack/release-notes/index.html
4. LeLaN source code, commit a41d478: https://github.com/NHirose/learning-language-navigation
5. Hirose et al., LeLaN, CoRL 2024: https://arxiv.org/abs/2410.03603
6. Shah et al., ViNT: https://arxiv.org/abs/2306.14846
7. Sridhar et al., NoMaD: https://arxiv.org/abs/2310.07896
8. Hirose et al., OmniVLA: https://arxiv.org/abs/2509.19480 and https://huggingface.co/NHirose/omnivla-edge
9. Kim et al., OpenVLA: https://arxiv.org/abs/2406.09246
10. NaVILA: https://arxiv.org/abs/2412.04453
11. Uni-NaVid: https://github.com/jzhzhang/Uni-NaVid
12. openpi: https://github.com/Physical-Intelligence/openpi
13. SmolVLA: https://huggingface.co/blog/smolvla
14. YOLO26 on Jetson Orin Nano Super benchmark study: https://arxiv.org/abs/2609.13551
15. PyTorch TorchScript documentation: https://docs.pytorch.org/docs/2.9/jit.html
16. NVIDIA forum, torch.compile on Orin Nano: https://forums.developer.nvidia.com/t/cuda-12-4-on-jetson-orin-cuda-driver-runtime-api-version-mismatch/303208
17. Torch-TensorRT on JetPack: https://docs.pytorch.org/TensorRT/getting_started/jetpack.html
18. torch2trt: https://github.com/NVIDIA-AI-IOT/torch2trt
19. ONNX Runtime install page: https://onnxruntime.ai/docs/install/
20. Triton on Jetson: https://docs.nvidia.com/deeplearning/triton-inference-server/user-guide/docs/user_guide/jetson.html
21. OpenVINO supported devices: https://docs.openvino.ai/2025/documentation/compatibility-and-support/supported-devices.html
22. ExecuTorch TensorRT backend: https://docs.pytorch.org/executorch/main/backends/tensorrt/tensorrt-overview.html
23. TensorRT engine compatibility: https://docs.nvidia.com/deeplearning/tensorrt/latest/inference-library/engine-compatibility.html
24. Community Orin Nano benchmarks (YOLOv8n): https://github.com/hokwangchoi/jetson-orin-nano-benchmarks
25. TensorRT FP16 layer-norm warning: https://github.com/pytorch/TensorRT/issues/2730
26. ViT on Jetson benchmark study: https://arxiv.org/abs/2512.09792
27. Jetson Orin Nano power and performance guide: https://docs.nvidia.com/jetson/archives/r36.5/DeveloperGuide/SD/PlatformPowerAndPerformance/JetsonOrinNanoSeriesJetsonOrinNxSeriesAndJetsonAgxOrinSeries.html
28. NVIDIA forum, INT8 on Orin Nano with Model Optimizer: https://forums.developer.nvidia.com/t/tensorrt-model-optimizer-int8-quantization-causes-2-7x-performance-regression-on-jetson-orin-nano-4gb-vit-s-dpt-architecture/357835
29. Wu et al., Integer Quantization for Deep Learning Inference: https://arxiv.org/abs/2004.09602
30. Ding et al., Reg-PTQ, CVPR 2024: https://openaccess.thecvf.com/content/CVPR2024/html/Ding_Reg-PTQ_Regression-specialized_Post-training_Quantization_for_Fully_Quantized_Object_Detector_CVPR_2024_paper.html
31. TensorRT 10.1 release notes: https://docs.nvidia.com/deeplearning/tensorrt/10.x.x/getting-started/release-notes-10/10.1.0.html
32. pytorch-quantization toolkit status: https://github.com/NVIDIA/TensorRT/tree/main/tools/pytorch-quantization
33. TensorRT, working with quantized types: https://docs.nvidia.com/deeplearning/tensorrt/10.x.x/inference-library/work-quantized-types.html
34. NVIDIA forum, sparsity in TensorRT: https://forums.developer.nvidia.com/t/accelerating-inference-with-sparsity-using-the-nvidia-ampere-architecture-and-nvidia-tensorrt/184179
35. NVIDIA, PyTorch for Jetson release notes: https://docs.nvidia.com/deeplearning/frameworks/install-pytorch-jetson-platform-release-notes/pytorch-jetson-rel.html
36. NVIDIA forum, CPU-only torch after generic install: https://forums.developer.nvidia.com/t/install-pytorch-torchvision-native-install-for-jetpack-6-1-l4t-r36-4-0-on-jetson-agx-orin/350862
37. NVIDIA forum, PyTorch for Jetson: https://forums.developer.nvidia.com/t/pytorch-for-jetson/72048
38. NVIDIA, JetPack 6.2 Super mode: https://developer.nvidia.com/blog/nvidia-jetpack-6-2-brings-super-mode-to-nvidia-jetson-orin-nano-and-jetson-orin-nx-modules
39. jetson-containers: https://github.com/dusty-nv/jetson-containers
40. MLPerf Inference rules: https://github.com/mlcommons/inference_policies/blob/master/inference_rules.adoc
41. PyTorch CUDA semantics: https://docs.pytorch.org/docs/2.5/notes/cuda.html
42. NVIDIA forum, nvidia-smi on Orin Nano: https://forums.developer.nvidia.com/t/jetson-orin-nano-not-reporting-cpu-gpu-information-correctly/328825 and tegrastats: https://docs.nvidia.com/jetson/archives/r36.4.3/DeveloperGuide/AT/JetsonLinuxDevelopmentTools/TegrastatsUtility.html
43. Polygraphy comparison defaults: https://docs.nvidia.com/deeplearning/tensorrt/latest/_static/polygraphy/comparator/compare_func.html
44. Kress-Gazit et al., Robot Learning as an Empirical Science: https://arxiv.org/abs/2409.09491
45. Anderson et al., On Evaluation of Embodied Navigation Agents: https://arxiv.org/abs/1807.06757
46. Brown, Cai and DasGupta, Interval Estimation for a Binomial Proportion: https://projecteuclid.org/euclid.ss/1009213286
47. Dietterich, Approximate Statistical Tests for Comparing Supervised Classification Learning Algorithms: https://web.engr.oregonstate.edu/~tgd/publications/dietterich-approximate-statistical-tests-nc1998.pdf
