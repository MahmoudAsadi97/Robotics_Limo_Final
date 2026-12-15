# Direction check criteria fixed before acquisition

Distances are in meters and angles are expressed in laser_link. Zero degrees is the model's forward bearing and +90° is its left bearing. The classroom URDF fixed joint specifies a translation of (0.103, 0, −0.034) m from base_link and zero rotation. These values motivate where to look. EXP_SCAN_008 verified that scan geometry spans −110° to +110°.

| Landmark | Evidence required per scan |
|---|---|
| Front box | At least five adjacent near-face rays inside ±8° which cross 0°. Fit a face whose normal is within 12° of straight ahead. Both edges must lie within ±50°, with an apparent width of 8–80° and a center within 8° of straight ahead. Beyond each edge, require three adjacent farther returns within 8°, by at least 0.10 m or 15% of face distance, whichever is larger. |
| Left wall | Within 75–105°, require at least 12 contiguous returns spanning 20° and covering both sides of 90°. The fitted normal must lie within 12° of the predicted left direction. The 90th percentile perpendicular residual must be at most 0.025 m or 3% of wall distance, whichever is larger. A planar range model must have a root mean square residual at most 75% of that for a constant-radius arc. An arc with constant range supplies no wall evidence. |
| Temporal agreement | At least three scans and at least 80% of all scans must support both features. The distances must remain stable within 0.05 m or 8%, whichever is larger. |
| Independently measured distances | Compare each available tape measurement to its estimated perpendicular surface distance. Report the signed error and assess against 0.05 m or 10% of the measured distance, whichever is larger. A set-down target distance or visual estimate has no standing as a tape measurement. |

The expected scene can be inconclusive if the box is below the scan plane, its edges are hidden, or it provides too few valid returns. Empty bins are unknown. The tests score the geometric pattern and retain individual landmark results. A single arrangement supplies no evidence about moving-obstacle reaction time, wheel-command stopping, or whole-room localization.
