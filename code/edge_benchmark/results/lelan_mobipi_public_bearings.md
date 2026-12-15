# LeLaN initial-turn check on public images

On 9 December 2026, two GitHub-hosted CPU runs each scored 4 of 8 target bearings with the externally fine-tuned Stanford Mobiπ LeLaN checkpoint. Only the oven received a correct initial turn in both orientations. Both prompts were correct together in one of the four fixed views, the mirrored kitchen.

The original LeLaN release folder returned HTTP 401 on the hosted runner. The tested weights came from Stanford's release of its simulation fine-tune. The model was frozen for this experiment. [LeLaN release](https://github.com/NHirose/learning-language-navigation#loading-the-model-weights) · [Stanford checkpoint provenance](https://github.com/yjy0625/mobipi/tree/19b130b8ada3f7e029918449c12d433e9e629ca1#25-running-lelan)

## Measurements

The test held each RGB image fixed and changed only the text prompt. The expected initial turn comes from the annotated target's horizontal image position. Mirroring reverses the expectation and controls for a preference for a particular side. Left is positive angular velocity. Absolute angular speeds up to 0.01 rad/s count as straight. These choices were fixed before inference. The test covers two independent photographs and their mirror views.

| Scene | View | Target prompt | Expected | First angular velocity (rad/s) | Predicted | Match |
| --- | --- | --- | --- | ---: | --- | --- |
| Living room | Original | chair | left | 0.00086 | straight | No |
| Living room | Mirrored | chair | right | 0.01654 | left | No |
| Living room | Original | couch | right | -0.17176 | right | Yes |
| Living room | Mirrored | couch | left | -0.01466 | right | No |
| Kitchen | Original | oven | left | 0.14924 | left | Yes |
| Kitchen | Mirrored | oven | right | -0.02070 | right | Yes |
| Kitchen | Original | refrigerator | right | 0.06670 | left | No |
| Kitchen | Mirrored | refrigerator | left | 0.04123 | left | Yes |

The chair was on the left in the original living room. Its small positive output fell inside the predeclared straight band. The refrigerator elicited a left turn in both kitchen orientations. These examples show sensitivity to the prompt and inconsistent target direction on this small set. Assessing arrival, obstacle response, or LIMO accuracy requires separate evidence.

## Reproduction and evidence

- Checkpoint file `lelan_finetuned.pth`, SHA-256 `654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48`. The repeat run checked the digest before loading.
- Upstream LeLaN revision `a41d478cb966eabce78af2b79e6cbfef3aebd589`. Each run used FP32 on CPU with PyTorch 2.6.0+cpu. All 24 forward and angular velocity pairs per case were finite. Two forward passes per case agreed within an absolute tolerance of 0.000001.
- The inputs were COCO val2017 scenes 4495 and 802. The runner verified their image contents against pinned Git blobs. [Labeled public inputs](https://github.com/lightly-ai/coco128_yolo/tree/597a114549f376f20ab93a84f776f588c99163e3/object_detection)
- The experiment used no ROS connection. The runs include JSON artifacts with input hashes, checkpoint retrieval status and the full predicted horizons. [First completed run](https://github.com/mahmoud-oscar-tofa/limo_nav/actions/runs/48316328207) · [Independent repeat with per-case logs](https://github.com/mahmoud-oscar-tofa/limo_nav/actions/runs/48317380627) · [Inference and scoring code](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/9b958a64e30cd428370f6dcb5f6afd462a77e2ab/code/edge_benchmark/lelan_baseline.py)
