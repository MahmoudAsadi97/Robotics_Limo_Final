# GPU memory for text-guided TensorRT inference

On limo003367, loading only the text portion of the Stanford Mobiπ LeLaN checkpoint reduced **peak allocated GPU memory from 680.63 MB to 328.71 MB**. The measured reduction was 351,921,664 bytes (51.7%). Both fresh processes in each arm reproduced the earlier hybrid reference actions exactly on the same eight cases. These measurements cover the full raw-prompt software path run with a common, instrumented allocator. The earlier 5.82 ms timing covers only the visual/action stage.

| Batch one, eight public prompt/image cases | Full checkpoint + engine | Compact text + same engine |
|---|---:|---:|
| Peak allocated, both blocks (decimal MB) | 680.63 | 328.71 |
| Peak reserved, both blocks (decimal MB) | 742.39 | 343.93 |
| Model files needed (bytes) | 507,823,930 | 308,075,513 |
| Archived action-horizon parity | 8/8 exact | 8/8 exact |
| Correct first-turn bearings | 4/8 | 4/8 |

**Why the allocation changed.** The previous hybrid loaded the entire CLIP module onto the GPU for encode_text, including the original CLIP visual tower. TensorRT already supplied the navigation image and action computation. The compact file contains only the 149 named text tensors needed by the pinned CLIP implementation. Tokenization, prompt cache invalidation, FP32 text encoding and the FP16-enabled engine use the same inputs as before. The experiment measured seven TensorRT allocations, 60,645,892 requested bytes at their combined peak, and zero remaining after teardown. The engine reported a static context requirement of 7,033,344 bytes. That number is already represented where allocated and must not be added to the total peak.

**What the counter covers.** Both arms routed TensorRT allocator callbacks through the same PyTorch CUDA caching allocator. An 8 MiB positive control was visible in that allocator before peak counters were reset. This captures concurrent live requests with a common high-water mark including the intercepted TensorRT allocations. CUDA context, driver allocations and library allocations outside either API remain unmeasured; memory reserved by PyTorch and unified system RAM are separate quantities. The profiles are specific to this Jetson and these inputs. The raw blocks include initialization, stream results, high-water marks and cleanup. The implementation and ownership contract of IGpuAllocator were checked against the installed 8.5 headers and NVIDIA's released bindings. [NVIDIA interface](https://github.com/NVIDIA/TensorRT/blob/release/8.5/include/NvInferRuntimeCommon.h) · [NVIDIA Python bindings](https://github.com/NVIDIA/TensorRT/blob/release/8.5/python/src/infer/pyCore.cpp)

**Raw-prompt latency.** A separate measurement used the default allocator, synchronized batch-one calls, two warmup cycles and ten timed cycles per process. Each cell below pools 80 measured calls across the two fresh processes. Text changes require a new encoding; repeated instructions use the cached vector. Timing starts at decoded host RGB and raw text and ends at the checked CPU action horizon. The input mix and short blocks are experimental conditions; they do not establish frame rate under live sensing.

| Prompt state | Full checkpoint mean / p95 (ms) | Compact text mean / p95 (ms) |
|---|---:|---:|
| Same prompt, cached | 12.10 / 13.17 | 12.01 / 12.91 |
| Prompt changed | 34.84 / 35.82 | 35.85 / 37.14 |

The demonstrated benefit is memory and model-file size. Small timing differences depend on process and load; each arm produces the same predictions on these cases. A CPU-traced TorchScript alternative agreed perfectly on CPU and then failed on CUDA due to a fixed-device attention mask. The eager text-only path uses the upstream device-aware mask and passed the CUDA replay. These inputs establish numerical equivalence; the archived absent-cup failure still applies. [Method, failed attempts and reproduction](../experiments/EXP_HYBRID_MEMORY_002/procedure.md) · [Raw-statistics aggregation](../experiments/EXP_HYBRID_MEMORY_002/comparison.json)
