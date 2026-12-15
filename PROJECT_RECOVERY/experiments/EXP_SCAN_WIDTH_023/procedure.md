# Stationary LiDAR field-of-view observation

Compare the saved classroom profile (−110° to +110°) with one private scanner process requesting −180° to +180°. Record the published angle grid, actual rear returns, and the original gate's decisions over five seconds. The scanner can rotate. The chassis stays stationary. The operator authorized autonomous chassis-stationary tests after EXP_GUI_013. This observation requires no change to the installed ROS configuration, model, base device or shared graph.

Use the frozen 014 scanner sandbox, 008 classroom driver and 009 per-beam observer. Override only the two angular bounds of the private YAML after verifying the stock configuration. Rehearse once without the device. Before physical capture, verify host, scanner identity and ownership, competing services/containers, and the rehearsal. Use the existing container deadline and one exclusive claim per attempt. After exit check resource ownership again. Keep the 5° rule and evaluate each entire scan independently. Platform geometry, reflection, occlusion and scene changes can affect returns. An expanded message alone cannot establish free space or validate braking.

## Results on limo003367

The device-free fixture saw no scanner. The first host attempt ended on a Python import error in the precheck before the scanner was opened. We fixed the helper import and ran the capture under a new attempt ID. Its private ROS graph recorded **51 scans in five seconds**. Every scan contained 63–87 valid rear returns beyond the old ±110° window. Each scan's nearest reported return was 0.03–0.06 m from the sensor. All 51 turn evaluations returned `lidar_stop` under the original 0.40 m stop rule. The largest forward gap in each scan ranged from 5.87° to 30.42° against the 5° limit. Full-circle angular gaps also remained. All 51 forward evaluations returned `front_unobserved`.

The scanner exited cleanly and the host ownership checks passed after capture. Zero chassis commands were issued. These measurements establish that the wider output contains returns. The sensor alone cannot distinguish the robot's structure, nearby objects and low-range artifacts. Before anyone proposes masking these returns, independently identify what the rear rays intersect on this unit and validate the mount and body geometry against known stationary landmarks. Retain the vetoes during investigation. The original scan and this later scene were recorded at different times.

[Device-free rehearsal](fixture.json) · [First precheck failure](live-20261211T125621Z-IAmuxIAi/scan.stderr) · [Raw physical beams and configuration](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/89f9dfde08d44c5269a5422e093e33793ca34309/PROJECT_RECOVERY/experiments/EXP_SCAN_WIDTH_023/live-20261211T125638Z-kZMAOIlE/scan.json) · [Postcheck](live-20261211T125638Z-kZMAOIlE/postcheck.json) · [Coverage and ranges](result.json)

Reproduce from the repository root with the Python standard library.

```bash
d=PROJECT_RECOVERY/experiments/EXP_SCAN_WIDTH_023
python3 -B -S "$d/score.py" "$d/live-20261211T125638Z-kZMAOIlE" | diff - "$d/result.json"
```
