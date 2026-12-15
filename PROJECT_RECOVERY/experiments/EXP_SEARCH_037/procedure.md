# Stationary phase and automatic search · 14 December 2026

Mahmoud clarified that the ten seconds are the start of the search mission. Codex updated the implementation for Person B in a private Mahmoud_Dev checkout based on 33d4964. This supersedes the default viewer timeout in [036](../EXP_TIMER_036/procedure.md). Tests used the [stationary authorization](../../TEST_APPROVALS.md) for log analysis, a read-only graph query, isolated inference and simulation. The operator ran the preceding stationary camera test. No physical movement, base driver startup or drive command occurred in 037.

## What happened on the robot

The pasted terminal log contains two runs. The later one shows the worker becoming ready, the previous ten-second viewer deliberately starting shutdown, then a timeout writing sensor bytes to the socket in export.py. The operator's screenshot shows a disconnected page with a five-second-old scan. Camera setup and scanner checksum warnings also occurred. The local release check passed. The timeout followed the shutdown message. It did not trigger a mission.

[Measured window](observation.json) covers all 72 recorded results in the operator's second run on limo003520. The highest raw box or carrying case score was 0.2583. None reached the displayed 0.31 threshold. Median age at result was 132 ms and one result exceeded 250 ms. Object presence and placement were not independently labeled. Logs, images and the pasted text stay local.

## Two paths

* The [supervised mission](../../../testing/integration/final_mission.py) already requires an active course graph, verified stop and guard route, target-bound observations, a supervised terminal and explicit trial approval. Named missions now [hold for ten seconds](../../../testing/integration/search_course.py) after these checks and automatically enter search while keeping the same sensor session. Empty views are allowed. The stationary phase checks pose, wheel movement, fresh observations, local stop, terminal and graph. The 180-second mission budget includes this phase. A fault stops the request with no retry. The older nearest-box course is unchanged.
* The [read-only dashboard](../../../testing/integration/hallway.py) on domain 94 runs a ten-second countdown at model readiness. It takes one read-only readiness snapshot on course domain 93 and remains live for another 180 seconds unless stopped or a critical process fails. Expand the status bar for details. Changing the display prompt does not rearm the check. Even a healthy snapshot gives the viewer no authority to send goals. During teardown it drains the socket until the exporter closes. A socket test covered in-flight data. Hardware teardown with this revision remains unverified.

The [read-only client](readiness.json) exited 2 with 11 unmet conditions on this unit. A WebKit test with synthetic imagery, a real domain 93 query and no sensor drivers retained the camera and LiDAR panels after ten seconds and showed the same [blocked status](dashboard.json). This unit is still outside the physical launcher allowlist. Resolve the [physical stop and commissioning requirements](../../SAFETY_PROTOCOL.md), guard, watchdog, odometry, mapping, sensor transforms and actions before a separately approved supervised trial. Never promote the stationary dashboard to a drive session.

## Reproduce from the updated branch

For the **stationary diagnostic only**, follow the camera and scanner preflight in [032](../EXP_HALLWAY_032/procedure.md) on limo003520. Forward port 8767, open the viewer and use Ctrl+C to stop early.

```bash
bash testing/integration/hallway.sh --hallway --target 'black box'
```

For the software checks, use separate runs. The dashboard simulation uses synthetic geometry. Click Run simulation and observe the countdown, search and return.

```bash
python3 -B PROJECT_RECOVERY/experiments/EXP_SEARCH_037/measure.py ~/limo-hallway-9y0k0por
source /opt/ros/foxy/setup.bash
cd testing/integration
python3 -B -m unittest discover -v
bash final_test.sh rehearse-search 'go to the black box'
bash hallway.sh --search-demo --seconds 600
```

[55 tests](tests.txt) passed. The [ROS fixture](ros-search.txt) used the same private network-disabled Jazzy environment as [034](../EXP_SEARCH_034/procedure.md). The first goal arrived 10.084 s after entry to the approved fixture. Simulated motion covered 3.90 m in total, reached 0.65 m stand-off and returned to the origin. An injected LiDAR stop cancelled an accepted turn. A stop before the countdown completed produced zero additional goals. The first attempt failed in the second scenario because the fixture reused the previous trip's accumulated travel. The stationary check now uses distance since the current hold began. The overall travel limit remains in force. WebKit also showed Returned Home in the visual simulation.

The [historical timer fixture](../EXP_TIMER_036/rehearse.py) now explicitly isolates the timer from the new readiness query and monitoring interval. Its [GPU repeat](timer-only.json) used synthetic RGB and the same engine as 036. The new physical behavior remains untested. To locate the revision use `git log -1 --format=%H -- PROJECT_RECOVERY/experiments/EXP_SEARCH_037/procedure.md`.
