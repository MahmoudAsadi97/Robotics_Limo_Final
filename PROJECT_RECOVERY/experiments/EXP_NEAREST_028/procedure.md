# Closest detected box on the physical LIMO

On 11 December 2026 on limo003367, the Dabai DC1 provided a 640 × 480 MJPEG image and registered depth. A private, non-root school-image container received the two camera USB functions and the camera video nodes. It had no chassis, ROS network or LiDAR device. NanoOWL ran on the RGB pixels from the same observation. No wheel commands were issued. The standing stationary observation authorization applies.

Refresh the live viewer and click **Measure nearest box**. Stop the two-minute repeat monitor first if its detection job is active. The panel retains the sampled image and draws a green rectangle on the nearest measurable candidate. It can be opened separately at the viewer's `/nearest` endpoint. A new measurement needs both camera functions, the installed school and NanoOWL images, and the local model assets.

The Orbbec SDK 1.10.12 reports that hardware frame synchronization is unsupported on this sensor. An initial explicit sync request failed and interrupted the UVC preview. The working version requests software depth-to-color registration with the SDK's supported input profile, accepts a frameset with up to 50 ms difference between the two system timestamps, and checks calibration dimensions. The preview driver can be partially detached during SDK use. The observation includes a camera-only release check and restores the UVC binding if necessary. Direct color previews resumed after the test.

For each detector rectangle the code takes the central half of the width and height, converts registered depth samples to approximate camera-relative radial distances with the RGB pinhole intrinsics, and reports their median. At least half the sampled pixels and at least 16 samples must have valid positive depth. If any candidate has insufficient depth, or another candidate's lower quartile overlaps the closest candidate's upper quartile, selection stays unresolved. Quartiles describe variation among pixels, not calibrated measurement uncertainty. Nearby furniture can still produce false detections. No independently surveyed distance or base-to-camera calibration was available.

| Stationary observation | Candidates | Median camera range | RGB/depth timestamp difference | Notes |
|---|---:|---:|---:|---|
| Prototype | 1 | 2.186 m | 43.558 ms | 194,140 valid depth pixels in full image. Candidate quartiles 2.170–2.202 m. |
| Dashboard | 1 | 2.183 m | 36.985 ms | Green rectangle matched the visible dark case alongside the table. Observation completed in 27.54 s including setup and inference. |

Multi-candidate ordering, missing range, overlapping ranges and an empty scene were tested using synthetic depth arrays. Neither stationary observation contained two simultaneous candidates. The range is to the visible surface from the camera. It is not a travel distance. Live localization, saving the starting pose, fresh closed-loop sensing, obstacle avoidance and verified physical stop behavior still gate the physical round trip.
