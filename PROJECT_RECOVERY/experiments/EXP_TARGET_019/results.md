# One stationary chair observation

The archived YOLO26n detector found zero chair candidates at the preselected score threshold of 0.50. At 0.20 it returned one small candidate on the right, with a score of 0.291 and a box from (574, 104) to (639, 256) on the 640×480 image. At thresholds 0.35, 0.65 and 0.80 it returned zero. This single frame has no independent chair labels. The actual number of chairs, their identities and the intended target remain unknown. [Detector output](live-20261211T122615Z/detector.json)

The frozen Stanford Mobiπ LeLaN checkpoint and detector received identical RGB bytes with SHA-256 `5b514a0adda1c37643b11d39bba91e9d2a3925d72114854f08e5437ab07f1ca5`. LeLaN produced 24 finite action pairs for “chair.” They were logged in a private worker. The scene had no LiDAR observation in this experiment, and the detector ran independently of LeLaN. This run establishes same-frame provenance and timing for the target diagnostic. [Camera transfer](live-20261211T122615Z/result.json) · [LeLaN output](live-20261211T122615Z/policy.json)

| Event | Age from camera-reported start of exposure |
| --- | ---: |
| Warm buffer sequence 2 dequeued | 32.24 ms |
| Complete RGB frame in host memory | 159.32 ms |
| LeLaN finished | 185.78 ms |
| LeLaN result at host | 199.97 ms |
| Detector finished | 249.06 ms |
| Both results at host | 257.69 ms |

LeLaN computation took 19.63 ms. Detector preprocessing, ONNX inference and filtering took 5.11, 66.58 and 9.82 ms, respectively. Using the earlier project allowance of 250 ms, the host had both outputs 7.69 ms past the allowance. These times use one host monotonic clock and the camera-provided exposure timestamp. Optical timing uncertainty was unmeasured. [Timing evidence](live-20261211T122615Z/result.json)

The generated-frame rehearsal exercised both real model binaries and recovered the expected input digest. Constructed detector rows checked clipping and duplicate suppression. During the single live capture the only sensor mapped was the Dabai camera. All three components exited successfully. Host checks found the expected camera and no visible conflicting owner before and after the observation. Inputs traveled through memory pipes. The experiment retained scores, coordinates, model and image digests, timestamps, and policy predictions. [Fixture](fixture/result.json) · [Precheck](live-20261211T122615Z/precheck.json) · [Postcheck](live-20261211T122615Z/postcheck.json)

The 9,771,487-byte detector export matches the existing archive inventory. Class 56 and the 320-pixel letterbox transformation came from the archived-image replay. The model executed using ONNX Runtime 1.16.3 CPU and OpenCV 4.8.1. Model confidence is uncalibrated. [Reference inventory](../../evidence/references/members.csv) · [Preprocessing](../../../testing/evaluation/replay_stationary.py) · [Procedure](procedure.md)

Recheck the saved evidence with `python3 -B verify.py fixture live-20261211T122615Z` from this directory.
