# EXP_GUI_013 · Forward camera view on limo003367

**One live frame inspected, 11 December 2026 at 20:01:23 Asia/Shanghai.** A dark rectangular equipment case with two visible latches occupied the center of the image. A white wall ran along the left side. Rows of chairs and tables were on the right, with a door and a lit exit sign behind the case. This directly confirms the visible layout at the time of this image. The earlier LiDAR record was taken separately.

The existing shared display was inaccessible to the SSH login. A private Qt viewer on the Jetson displayed the newly captured 640 × 480 Dabai RGB frame. The camera payload and the displayed window had matching RGB SHA-256 digests. The temporary PNG was removed from RAM after visual inspection. No wheel commands were issued. The postcheck found no visible camera owner or conflicting running container. The approved capture is closed.

A pre-start source check found that the preview precheck itself had changed during rehearsal. No camera opened during that check. The final source passed the hardware-free rehearsal before the single live capture. [Initial source check](initial-source-check.json) · [Final rehearsal](../fixture/verification.json) · [Live receipt](receipt.json) · [Device release](postcheck.json)
