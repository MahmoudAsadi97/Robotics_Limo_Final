# Why the visible black box missed detection

On 11 December 2026 on `limo003367`, NanoOWL proposed a black box at the floor object visible in Mahmoud’s screenshot in **all five native camera frames**. Every strongest native proposal passed the 0.10 score threshold. Only 20.7–28.5% of its central pixels passed the darkness test, which requires at least 50%. The detector therefore reported zero accepted boxes. The diagnostic estimated a median camera-to-surface range of 3.368–3.371 m for these rejected rectangles. The mission never received these diagnostic ranges. No navigation goals or wheel commands were issued. [Per-frame evidence](detector.json)

## Five frames from the stationary robot

The coordinates below refer to the original 640 × 480 camera image. The target region for matching was the approximate screenshot rectangle `[345, 208, 410, 257]`, in left, top, right, bottom order. A proposal matched this region when their intersection over union was at least 0.50. The frames span 5.18 seconds of the same view. For each frame the table gives the strongest matching proposal under the prompt “a black box.” The depth quartiles describe variation among pixels on the proposed surface. No independent tape measurement accompanied this capture.

| UTC acquisition time | Native rectangle (px) | Score | Dark pixels in center | Depth Q25 / median / Q75 (m) |
| --- | --- | ---: | ---: | --- |
| 14:59:35.624 | 347.5, 203.7, 413.1, 254.1 | 0.1041 | 20.7% | 3.318 / 3.370 / 3.381 |
| 14:59:36.260 | 347.5, 203.6, 413.8, 254.3 | 0.1131 | 28.5% | 3.321 / 3.370 / 3.382 |
| 14:59:39.200 | 346.9, 203.8, 413.1, 254.1 | 0.1088 | 23.6% | 3.316 / 3.368 / 3.377 |
| 14:59:40.136 | 346.9, 203.8, 413.1, 254.1 | 0.1302 | 24.2% | 3.321 / 3.371 / 3.385 |
| 14:59:40.804 | 347.5, 203.4, 413.8, 254.3 | 0.1373 | 24.4% | 3.315 / 3.368 / 3.379 |

## Crop comparison on the same pixels

Each row aggregates five inferences. Positive prompts were “a black box” and “a black rectangular carrying case.” The score and dark-fraction ranges cover the strongest matching positive proposal per frame. The rejection counts cover **every** matching positive proposal. The left crop ends at native x = 320, so it excludes the pictured object. All 25 view inferences returned zero accepted boxes anywhere in the image. No strongest matching proposal overlapped a competing chair or monitor by more than 0.50 IoU.

| View | Frames with matching proposal | Score range | Dark fraction range | Failed darkness only | Failed score and darkness | Worker round trip (ms) |
| --- | ---: | --- | --- | ---: | ---: | --- |
| Full frame | 5 / 5 | 0.1041–0.1373 | 0.207–0.285 | 5 | 4 | 84.1–152.7 |
| Center, 2× | 5 / 5 | 0.3078–0.5516 | 0.214–0.313 | 11 | 3 | 77.2–88.0 |
| Left, 2× | 0 / 5 | — | — | 0 | 0 | 73.5–80.9 |
| Right, 2× | 5 / 5 | 0.1228–0.1752 | 0.209–0.301 | 5 | 5 | 80.2–94.1 |
| Center, 1.5× | 5 / 5 | 0.4302–0.4694 | 0.233–0.280 | 10 | 0 | 84.7–92.1 |

Cropping improved the center-view scores. The same color gate still rejected those proposals. The recorded times include delivering one RGB buffer to the resident worker and waiting for its reply. Sensor acquisition, model startup and robot control are outside that timing interval.

## Three private classroom reference photographs

The same worker, prompts, view windows and acceptance rules were applied to three existing classroom photos resized to 640 × 480. The counts below are accepted proposals. These photos include the robot and its display. They lack independent box-presence and bounding-box labels, and do not constitute a verified target-absent dataset. The counts cannot establish a false-positive rate. They have no registered depth.

| Local reference | Full | Center 2× | Left 2× | Right 2× | Center 1.5× | Full-view accepted score / dark fraction |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1.jpeg | 1 | 0 | 0 | 0 | 0 | 0.4213 / 0.630 |
| 3.jpeg | 1 | 0 | 0 | 0 | 0 | 0.1192 / 0.513 |
| 4.jpeg | 1 | 1 | 1 | 0 | 1 | 0.2229 / 0.569 |

## How to reproduce the comparison

1. The source revision was `e36b66fadb23f9c5113262683c13fbe3bd604d77`. The stationary observer subscribed on the Foxy sensor graph with sensor-data QoS to `/camera/color/image_raw`, `/camera/depth/image_raw` and `/camera/color/camera_info`. Over at most 14 seconds it selected up to five RGB acquisitions separated by at least 450 ms. For each it selected the nearest depth and calibration stamps in eight-sample buffers. It required a common optical frame, maximum RGB-to-depth and RGB-to-calibration skew of 50 ms, and RGB age below 450 ms. RGB8 and BGR8 were accepted, with BGR converted to RGB. Registered little-endian 16UC1 depth was converted to meters using a factor of 0.001.
2. After releasing the subscribers and waiting for the earlier GPU worker to exit, the observer scored the five cached RGB frames offline with the pinned NanoOWL worker. Each view was the native rectangle in `views_native_xyxy` in the evidence file. Each rectangle was resized with OpenCV linear interpolation to 640 × 480 and sent as contiguous RGB8. The observer checked the worker’s returned SHA-256 against the transmitted bytes. Full frames and crops were evaluated independently.
3. The worker requested model detections at score 0.05, clipped boxes to the input image and excluded boxes narrower or shorter than 12 pixels. For each remaining proposal it cropped 20% off each edge. A central pixel counted as dark when every RGB channel was at most 85. The positive-query score minimum was 0.10 and the central dark-fraction minimum was 0.50. An overlapping chair or monitor with IoU above 0.50 and an equal or higher score vetoed a proposal. Overlapping positive duplicates were suppressed in descending score order. [Detector implementation](../../../testing/integration/box_detector.py)
4. For a resized view starting at native coordinates `(x0, y0)` with width `w` and height `h`, recover a native corner as `(x0 + x*w/640, y0 + y*h/480)`. The observer rounded remapped coordinates to one decimal place before measuring range on the original registered depth. In the central half of the proposed width and height it required at least 16 positive finite depth samples and 50% coverage. It converted each sample to radial surface range using that frame’s focal lengths and principal point, then recorded its 25th, 50th and 75th percentiles. [Depth estimator](../../../testing/integration/nearest_box.py)
5. The evidence records per-frame source hashes, view timings, strongest matching proposals, rejection counts and accepted control rectangles. Original diagnostic numeric files were hashed before summarization. Camera and classroom pixels were excluded from publication. The five live frames were processed in memory, so a future session can audit the numbers and repeat the method with new acquisitions.

## Next detector experiment

Evaluate the current and a proposed exposure-aware dark-color rule on a separately labeled set. Include the same physical box at several distances and lighting levels, multiple boxes, and empty-room scenes with black monitor faces, robot displays, chair backs and bags. For each labeled object record proposal IoU, confidence, central brightness, measured range, acceptance and rejection reason. Compare missed targets and false accepts on held-out scenes and measure acquisition-to-observation latency. Maintaining the deployed thresholds keeps this diagnosis separate from any later decision to change the mission detector.

A fresh clone can verify the summarized counts and ranges using the [record verifier](verify.py). The [operator evidence](operator-run.json) came from the preceding live session.
