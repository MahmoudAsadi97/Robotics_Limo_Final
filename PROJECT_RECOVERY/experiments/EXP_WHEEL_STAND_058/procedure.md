# LM-003520 stand trial

Operator confirmed on 15 Dec 2026 that the chassis is secured on the stand, all four wheels clear and wall cable disconnected. Remain beside the unit, clear of the wheels. No floor travel, unattended operation, steering or reverse. The rear sector remains unverified. Do not apply stand results to floor navigation.

Stationary checks under standing authorization use ./limo.sh wheel-check with the real LiDAR, registered depth, local touchscreen stop, isolated ROS 2 guard and watchdog, mux, speed gate, collision monitor, host read-only chassis feedback and zero Twist. No base process or writable serial endpoint. Check identity, ownership, freshness, command routing and release. Sensors bounded to 95 s, isolated guest bounded to 60 s. Each attempt has a separate private log in ~/.local/state/limo-nav.

For a separate operator-approved single supervised stand trial, ./limo.sh wheel-test requests 0.05 m/s straight forward for 0.32 s (16 mm nominal unloaded wheel travel) with a 0.4 s independent software ceiling from first positive driver command. Stand-specific binary only. Driver takeover sends zero. The guard path has a 0.5 s watchdog, plus independent stand driver 100 ms input timeout. Abort and latch on touch, dashboard stop, loss of foreground supervisor or telemetry, unexpected feedback, stale timestamps, route change, clearance fault or stop request. Stop on any loss of supervision or support. Risks include unexpected wheel rotation, entanglement, movement of the support and unmeasured loss-of-communication stopping. Operator has the independent physical stop. Check both encoders and odometry at rest, during the pulse and after explicit zero, then release all devices. No auto-retry or firmware timeout test. The result cannot qualify autonomous operation.

Read-only floor comparison via ./limo.sh tf-check under standing authorization. Camera and LiDAR only as in experiment 056. No controller access.

## Planner-only follow-up

After the operator deferred further stand evidence, run ./limo.sh route-check under stationary authorization for live online mapping and path planning, limited to 95 s per attempt. Use the existing read-only chassis listener in an unchanged position, reject changed counters and nonzero motion, use real RGB-D and LiDAR, run the planner guest with no network or serial device and prohibit velocity publishers. No controller, spin or navigation goals. Use fresh SLAM only, evaluate the current exploration policy and record planner responses out and back. Save the map and result under the local session folder and check sensor release. No physical route or autonomous action is authorized by this report.

Diagnostic comparison only, forward 240 degrees in SLAM and unchanged complete scan for Nav2. Retain all original timestamps adjusted for the first beam and never clear obscured space. No hardware commands.

After the live planner proposed a 20 cm miss on return, require the exact planner goal cell in the launcher and diagnostics. Verify with a new full scan, fresh online map and both planner requests.

## Actual outcome, 15 Dec 2026, Asia/Shanghai

All work was local in /home/student/limo-compose.vT20m9hc/project, Mahmoud_Dev, 89f9dfd plus uncommitted changes. The operator allowed physical motion generally and initially reported a supported chassis. The support geometry was unresolved after the optical measurement. The operator explicitly skipped further evidence and requested the next step. There was no powered attempt, no write to the chassis, no confirmation entered, no simulation and no publication. The stand build is unverified on hardware. No approval carries forward.

The wheel stand checks exposed timing failures. The 18:03:35 and 18:08:31 checks latched on 304 and 299 ms touchscreen polling gaps. The 18:05:05 check saw a 610 ms obstacle cloud. The 18:07:45 check caught camera information aged 282 ms. The stand relay now requests more samples with the 250 ms veto unchanged. Waiting for the three touchscreen subscribers before reporting clear produced a 55.3 ms peak polling gap and 3.2 ms peak write duration at 18:09:23. That run still failed on the age of the obstacle cloud. The registered depth minimum was about 0.464 m and consistent with the previously visible floor. The sensor height check measured a 174.4 mm median over 12 frames, compared with 176.5 mm earlier. The camera cannot directly verify wheel support. The driver remained closed. A verified stand, stable timely data and an attended, individually authorized test are still needed before the first wheel pulse. A successful commanded stop would leave command loss stopping untested.

## Fresh map and path evidence

The diagnostic uses a private network-disabled container with no device mapping, ROS domain 95 and read-only input sockets. Online SLAM uses the wheel-feedback-anchored stationary odom to base_link transform and sensor mounts from experiment 056. There is no simulated odometry or motor interface. The probe preserves unknown and occupied cells, disables clearing rays and footprint clearing, and marks real scan and depth obstacles. The diagnostic uses a more conservative costmap than the moving stack. Its output cannot verify moving localization or the live controller. It does not run the detector. An 85 cm planning request tested the planner only, because the exploration policy had no eligible first viewpoint.

| Run | Evidence |
| --- | --- |
| 18:12:51 | Both SLAM and planner became active. The PNG writer rejected the coordinate type. Corrected and rendered the saved grid. |
| 18:14:13 | SLAM and the live map marked the start occupied. Nav2 rejected outbound and reported success with a return endpoint 0.20 m from home. The diagnostic rejected it. |
| 18:15:51 | The forward 240 degree comparison left the SLAM start unknown. Nav2 retained the full scan and marked the start occupied. The proposed return missed by 0.18 m. |
| 18:16:52 | After requesting exact goal cells, Nav2 rejected both legs with code 208 and no points. SLAM showed an unknown start with 6 occupied and 81 unknown cells in the 13 by 13 start region. Nav2 showed an occupied start. The log recorded 261 velocity and 261 wheel counter packets, zero velocity and unchanged counters. All devices released. |

The full-scan run had 3 to 27 returns under 0.10 m outside the front 240 degrees in the first ten sweeps, none inside that arc. The exact source remains unresolved. Skipping those angles for mapping alone did not establish clearance. No rear clearance gate or motion interlock changed. The launcher now requires the actual planner goal cell because the former 0.30 m fallback exceeded the mission home error limit of 0.12 m. The existing overlay is unchanged. Launch argument inspection passed. The planner logged 0.000000 tolerance on both final requests. Startup included the camera property error, scanner checksum warnings and temporary TF waits before activation.

[Full map report](/home/student/.local/state/limo-nav/route-8803jezq/route.png) · [Combined final log](/home/student/.local/state/limo-nav/20261215-181652-limo-74afa06d6a04.log)

Repeat the read-only measurement with `./limo.sh route-check` in the private checkout. Exit 2 means the planner or search policy found no acceptable round trip. Exit 0 means planning only. Do not treat either result as permission to drive. After resolving the physical cause of short returns and missing coverage, verify the start on both new maps, recheck freshness and the stand, then commission stopping before floor work.
