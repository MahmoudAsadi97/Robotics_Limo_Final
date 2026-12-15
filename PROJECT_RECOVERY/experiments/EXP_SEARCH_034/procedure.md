# Find a named object, approach and come home

On 14 December 2026 Mahmoud requested a classroom mission that can look beyond the starting view. Codex implemented and rehearsed this extension for Person B from Mahmoud_Dev at c391d5b in a separate checkout on limo003520. The proposal's visible-object LeLaN experiment and the earlier nearest-box course remain available separately. These tests used the [offline and isolated test authorization](../../TEST_APPROVALS.md). No camera, LiDAR, physical ROS graph or chassis was opened. No shared configuration changed.

## Watch a rehearsal

Run from the updated branch on the Jetson with the existing Foxy environment, NumPy and OpenCV.

```bash
bash testing/integration/hallway.sh --search-demo --seconds 600
```

Forward port 8767 over SSH and open http://127.0.0.1:8767/ locally. If occupied, add `--port 8768` and forward that port instead. Click **Run simulation**. Selecting a scene fills the instruction. Submitting again starts a fresh simulation. Ctrl+C ends the server. No motion interface exists in this mode. The normal stationary dashboard retains camera scores and sensor views.

The [visual rehearsal](../../../testing/integration/search_demo.py) uses a synthetic map, a 62° view, wall occlusion and ideal motion. A black box is behind the corner. A blue bottle is initially visible. Other accepted descriptions give an empty scene. The overhead view reveals the ground truth to the viewer. The planner receives observations only at settled headings. A WebKit browser under Xvfb exercised the form and showed the route, 0.65 m arrival and return in progress. Simulated visibility has no detector confidence.

## Mission contract

* [Search logic](../../../testing/integration/search_course.py) accepts one short English description after a verb such as “go for”, “go to”, “find” or “look for”. Return is implicit. This parser has a limited grammar. It does not interpret multi-step plans.
* Save map position and yaw. Inspect the forward view and up to seven further 45° headings. If empty, score possible new viewpoints by new visible free cells and edges of unknown space. Try up to three additional viewpoints. Sample straight segments with a 0.30 m clearance margin on known-free cells. Search requires a map and localization. It cannot guarantee coverage or see through a closed door.
* Use a unique target in two fresh settled frames within 0.20 m of each other. Turn to face it and confirm again. Monitor it during the approach, then confirm position and a 0.65 m stand-off within 0.15 m. Stop on ambiguous or intermittent matches. Search chooses the first confirmed view, without ranking rooms by distance.
* Reverse the recorded viewpoints to home, checking each leg again. Verify arrival within 0.12 m and 10°. The client reports success only after return. It uses exit 3 for a completed return after a miss, an out-of-course detection or insufficient approach budget. The maximums are 3 m radius from home, 8 m measured travel and 180 s. Time and distance reserves are estimates. Nav2 detours, adverse conditions and delays may prevent completion.
* [ROS mission](../../../testing/integration/final_mission.py) keeps the existing stop, watchdog, graph, terminal and freshness checks. A stop, fault, blocked leg, lost target on approach or failed pose check terminates the run. There is no return after a fault and no automatic restart.
* The opt-in `--instruction` argument must agree for the sensor pipeline and mission client. [Vision](../../../testing/integration/final_vision.py) uses a resident NanoOWL observer, registered depth, image digests, acquisition times and a [fixed candidate filter](../../../testing/integration/search_perception.py). The separate /mission/search_observations channel carries the target, scores and optical points. A different target or invalid observation cannot qualify. The 0.30 score is experimental. The black box also has appearance and competing-label checks. New descriptions require validation. Display controls cannot command the mission. Without the option the previous box course uses its original channel.

## Reproduce the tests

```bash
source /opt/ros/foxy/setup.bash
cd testing/integration
python3 -B -m unittest discover -v
bash final_test.sh rehearse-search 'go to the black box and come back'
bash final_test.sh rehearse
PYTHONPATH=. python3 -B ../../PROJECT_RECOVERY/experiments/EXP_SEARCH_034/probe.py
```

The [48 tests](final-tests.txt) passed under Python 3.8.10. The synthetic box route traveled 3.90 m. The direct bottle route traveled 2.30 m. A missing backpack returned with a miss. Additional cases include unknown space, changed obstacles, loss during approach, drift, malformed observations, wrong label, invalid depth and insufficient budget.

The [ROS search fixture](final-search.txt) sent four goals in metres, (1.25, 0), (1.25, 0.70), (1.25, 0), (0, 0). The synthetic target was at (1.25, 1.35). The fixture assigns the requested label and a fixed score to synthetic points revealed after clearing the divider. It provides instant ideal action responses. The [original course](final-legacy.txt) also passed. Both tests cancelled an accepted spin on injected LiDAR stop and issued zero additional goals with an unsafe initial scan. Each used a read-only, network-disabled Jazzy container, private domain 97, no physical devices and image sha256:02e330184201eb334bfb20b6838e957ff10736dbf30a24d4d21c9b5dc4e19ceb. Event timestamps are UTC nanoseconds. Zero simulated home error reflects the fixture. The action servers, braking and localization were simulated.

The separate [GPU probe](probe.txt) sent one 640×480 all-zero RGB frame twice with different prompts through the new adapter. Both returned zero accepted regions. Startup took 18.97 s. Black box took 664 ms and blue bottle 111 ms. These are individual requests, including text encoding. The first would exceed the 250 ms freshness limit. The worker's pinned [offline image](../../../testing/integration/box_gpu.sh) ran nonroot with only loopback, isolation checks and local [031 model assets](../EXP_SCENE_031/procedure.md). Engine SHA-256 was b88716868d4f844a212f624918411236cbceb55ad6af5ff882ff468c0bce9bc6. TensorRT warned about engine portability. No accuracy or latency distribution follows from blank input.

## Physical work still open

The [earlier hallway observation](../EXP_HALLWAY_033/procedure.md) ended with an empty errors object and a passed release check in the operator's local session. Its 3.83 m camera surface range does not establish a map target inside 3 m from home. Perform stationary removal and replacement tests and verify timing, depth, camera transforms and mapping on this unit. The live search bridge remains untested. The physical launcher still excludes limo003520. Verify the independent stop, braking, guard and command-loss watchdog with the safety owner and obtain fresh supervised approval before any drive-capable startup. See the [safety procedure](../../SAFETY_PROTOCOL.md). No physical search, round trip or learned-policy trial has been demonstrated here.

For the source revision use `git log -1 --format=%H -- PROJECT_RECOVERY/experiments/EXP_SEARCH_034/procedure.md` on origin/Mahmoud_Dev. Intermediate checks, screenshots and runtime logs remain local.
