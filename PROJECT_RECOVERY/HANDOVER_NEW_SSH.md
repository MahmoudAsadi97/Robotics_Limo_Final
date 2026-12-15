# Resume LIMO-NAV from a new SSH or Codex session

**15 December 2026 · [EXP_DIRECTION_064](experiments/EXP_DIRECTION_064/procedure.md).** Another session held the scanner and chassis. Once free and idle, run ./limo.sh live-check --target "black box" from /home/student/limo-compose.vT20m9hc/project. Check forward and turn summaries separately. Physical commissioning is outstanding.

**15 December 2026 · [EXP_BODY_MAP_063](experiments/EXP_BODY_MAP_063/procedure.md).** The last attempt reported chassis control mode 1. Wait for exclusive idle use before repeating the stationary route check in /home/student/limo-compose.vT20m9hc/project. Both sessions released the hardware. No driving.

**15 December 2026 · [EXP_SCAN_GRID_062](experiments/EXP_SCAN_GRID_062/procedure.md).** The scanner is off. Leave the fixed grid selected. The local lab note shows the sightline to inspect before retesting. No motion or publication.

**15 December 2026 · [EXP_PREFLIGHT_061](experiments/EXP_PREFLIGHT_061/procedure.md).** Use /home/student/limo-compose.vT20m9hc/project on LM-003520. Check logs before new work. Live motion remains blocked by raw coverage, start clearance, camera timing and missing physical commissioning. The user will run any driving command personally. Leave GitHub unchanged until requested.

**15 December 2026 · [EXP_SEARCH_MAP_060](experiments/EXP_SEARCH_MAP_060/procedure.md).** In the private checkout use ./limo.sh route-check for the default diagnostic or add --compare-body for the isolated SLAM input comparison. Both are stationary. Next obtain real rear coverage and recheck the raw departure corridor. Keep Git publication paused.

**15 December 2026 · [EXP_FOOTPRINT_059](experiments/EXP_FOOTPRINT_059/procedure.md).** In the private checkout use `./limo.sh route-check --compare-footprint` for a stationary comparison. Next trace the raw /map_live occupied start. The unknown border is diagnostic only. Keep the motion gates and publication pause.

**15 December 2026 · [EXP_WHEEL_STAND_058](experiments/EXP_WHEEL_STAND_058/procedure.md).** No active physical approval. Use the private Mahmoud_Dev checkout. Keep Git publication paused. Inspect the live costmap start, obstacle latency and support before any powered test.

**15 December 2026 · [EXP_SAFETY_LINK_057](experiments/EXP_SAFETY_LINK_057/procedure.md).** Use `./limo.sh safety-check` from the private checkout for the stationary ROS link and `./limo.sh touch-check` for a panel tap. No motor access. Keep the rear veto and commissioning checks. No commits or pushes.

**15 December 2026 · [EXP_SENSOR_TF_056](experiments/EXP_SENSOR_TF_056/procedure.md).** The operator moved to step 2. Run ./limo.sh tf-check in the private checkout to repeat the physical stationary TF test. The dashboard preflight now resolves sensor transforms. Rear coverage, external calibration and commissioning remain open. No commits or pushes.

**15 December 2026 · [EXP_LIDAR_MOUNT_055](experiments/EXP_LIDAR_MOUNT_055/procedure.md).** Step 1 identified likely chassis occlusion. Physical visibility remains unresolved. Inspect the panel at beam height and retest after correction. Do not advance to transforms or movement yet. Commits and pushes remain paused.

**15 December 2026 · [EXP_LIDAR_MOUNT_054](experiments/EXP_LIDAR_MOUNT_054/procedure.md).** The front and rear box comparison is complete. Investigate beam-height mounting and verify coverage at the rear corners before advancing. The latest overhead photo shows a cable trailing from the stationary robot. No driving, commits or pushes. Work is local in /home/student/limo-compose.vT20m9hc/project.

**14 December 2026 · [EXP_LIDAR_MOUNT_053](experiments/EXP_LIDAR_MOUNT_053/procedure.md).** Step 1 only. A separate service owns the scanner and chassis. Leave it untouched. After release use the guided panel comparison on an exclusively held stationary unit. All work remains local in /home/student/limo-compose.vT20m9hc/project. No commits or pushes.

**14 December 2026 · [EXP_SCAN_052](experiments/EXP_SCAN_052/procedure.md).** Keep all work local in /home/student/limo-compose.vT20m9hc/project on Mahmoud_Dev. LM-003520 was released after two stationary observations. Inspect rear returns, forward gaps, camera latency and calibration with the lab. No motion approval is active. Publication remains paused.

**14 December 2026 · [EXP_LIVE_051](experiments/EXP_LIVE_051/procedure.md).** Keep commits and pushes paused. Use only the private Mahmoud_Dev checkout /home/student/limo-compose.vT20m9hc/project. The physical test stopped before driver startup. Resolve the real scanner, stop signal, commissioning and sensor transforms with the lab.

**14 December 2026 · [EXP_MAPPING_050](experiments/EXP_MAPPING_050/procedure.md).** The operator paused all commits and pushes until explicitly requested. Use the local changes in /home/student/limo-compose.vT20m9hc/project on LM-003520. Inspect the rear scanner sightline with the drive disconnected. Keep physical motion disabled.

**14 December 2026 · [EXP_NAV_049](experiments/EXP_NAV_049/procedure.md).** Use /home/student/limo-compose.vT20m9hc/project on LM-003520. Read the integrated results before any action. Resolve rear scan coverage, verify mounts, local stop heartbeat and loss-of-command stopping with the lab. Keep physical motion disabled.

**14 December 2026 · [EXP_COMPOSE_048](experiments/EXP_COMPOSE_048/procedure.md).** Use /home/student/limo-compose.vT20m9hc/project on LM-003520. Start stationary monitoring with ./limo.sh start and follow ./limo.sh logs. Next integrate the live course graph and commission downstream stopping separately.

**14 December 2026 · [EXP_SAFETY_047](experiments/EXP_SAFETY_047/procedure.md).** Use the isolated safety stack test on this Jetson. The physical graph and braking remain unverified.

**14 December 2026 · [EXP_UART_046](experiments/EXP_UART_046/procedure.md).** Passive chassis reception passed on LM-003520. Next verify downstream command-loss stopping and the guarded ROS route.

**14 December 2026 · [EXP_FEEDBACK_045](experiments/EXP_FEEDBACK_045/procedure.md).** Next collect attended stationary UART feedback with the drive isolated. Only the metadata preflight ran on the physical unit.

**14 December 2026 · [EXP_DISTANCE_044](experiments/EXP_DISTANCE_044/procedure.md).** Use the four-metres option for isolated driver testing. Commissioning remains open.

**14 December 2026 · [EXP_PLACEMENT_043](experiments/EXP_PLACEMENT_043/procedure.md).** Next compare a visually similar distractor with timestamped placement. Exit the viewer with Ctrl+C once and wait.

**14 December 2026 · [EXP_CHASSIS_042](experiments/EXP_CHASSIS_042/procedure.md).** Run bash testing/integration/check_robot.sh "$HOME/limo-map-params.JROG26XV" on limo003520. The driver uses a private virtual port. Physical commissioning remains open.

**14 December 2026 · [EXP_PROFILE_041](experiments/EXP_PROFILE_041/procedure.md).** Run python3 -B testing/integration/robot_profile.py on a new unit. Verify the printed label. Next obtain unit-specific command-loss measurements and compare target placement with removal.

**14 December 2026 · [EXP_STOP_040](experiments/EXP_STOP_040/procedure.md).** Use --observe --mission-stop for a local supervised session with matching software. Host restrictions remain.

**14 December 2026 · [EXP_READY_039](experiments/EXP_READY_039/procedure.md).** On limo003520 the named readiness check now reports 13 unmet conditions. Verify unit-specific stopping and commissioning before any supervised start.

**14 December 2026 · [EXP_MAPPING_038](experiments/EXP_MAPPING_038/procedure.md).** Use the new search demo and regenerate private Nav2 parameters before offline inspection. Start a fresh mapping session after relocation when authorized. Never reuse a previous room’s running mapper. Physical startup remains blocked on limo003520.

**14 December 2026 · [EXP_SEARCH_037](experiments/EXP_SEARCH_037/procedure.md).** The ten seconds now precede automatic search in the supervised named mission. The hallway viewer remains read-only, checks the separate course graph and stays live for 180 more seconds. The 11 blockers persist on limo003520. Next verify unit-specific stop and localization with the lab.

**14 December 2026 · [EXP_TIMER_036](experiments/EXP_TIMER_036/procedure.md).** Use `bash testing/integration/hallway.sh --hallway` for ten seconds after model readiness. Omit the old 300-second override. The live motion prerequisites in 035 still apply.

**14 December 2026 · [EXP_READY_035](experiments/EXP_READY_035/procedure.md).** On limo003520, the sensor metadata preflight passed. The idle domain 93 readiness check exited 2 with 11 unmet conditions. Use the private build and inspection steps in 035. Keep tests stationary pending unit-specific commissioning.

**14 December 2026 · [EXP_SEARCH_034](experiments/EXP_SEARCH_034/procedure.md).** Current classroom goal supersedes the home-only sweep described below. Run the synthetic dashboard from the updated branch. Next validate named targets with stationary removal and replacement, then verify timing and mapped poses. The live search bridge and chassis remain uncommissioned on limo003520. No motion approval carries over.

**14 December 2026 · [operator hallway observation](experiments/EXP_HALLWAY_033/procedure.md).** Mahmoud ran the monitor on limo003520. Use the revised logger on the next launch and compare removal and replacement with the camera fixed. Avoid changing the occupied checkout during a run.

**14 December · [hallway monitor](experiments/EXP_HALLWAY_032/procedure.md).** Use the new stationary launcher on limo003520. Mahmoud runs the camera and LiDAR himself. The next check is an empty hallway, visible box and removal comparison. The monitor has device-free validation only.

**14 December 2026 · limo003520.** [EXP_SCENE_031](experiments/EXP_SCENE_031/procedure.md) verified a single camera capture and offline NanoOWL queries on a different Jetson. Follow its setup and fixture instructions for this unit. Previous LeLaN paths and engine identity differ. Next check a named object against distractors and absence, then verify this unit’s depth and LiDAR. No motion approval carries over.

**End of 11 December 2026 on `limo003367`.** Resume from `mahmoud-oscar-tofa/limo_nav`, branch **`Mahmoud_Dev`**. The project is in **phase 2 of 3**. The physical Jetson runs the language policy, camera, registered depth, LiDAR and detector. The black-box search, approach and return have passed in a private ROS rehearsal. The latest physical mission check exited before the mission client started. The project has **zero recorded physical round trips, zero held-out physical approach trials and zero of the requested 30–60 real expert demonstrations**. The figures below refer to different experiments with different denominators. [Official requirements](PROJECT_SPEC.md) · [Requirements ledger](REQUIREMENTS_TRACEABILITY.md) · [Final course](experiments/EXP_FINAL_029/procedure.md)

For a new Codex chat, paste this request after opening the branch.

> Resume LIMO-NAV from `mahmoud-oscar-tofa/limo_nav`, branch `Mahmoud_Dev`. Read `AGENTS.md` and `PROJECT_RECOVERY/HANDOVER_NEW_SSH.md`. Verify the checkout, replay experiment 030, then continue with the first unresolved task appropriate to this machine. Preserve the published data and motion permissions.

### What Mahmoud is trying to deliver

| Work | Goal and completion condition |
|---|---|
| Academic project | A typed request and on-board RGB input produce learned navigation actions on the LIMO Pro. A separate LiDAR filter limits motion. Compare the pretrained policy, a policy trained on real LIMO demonstrations and its optimized deployment on the same held-out inputs and physical trials. Mahmoud owns edge deployment and evaluation. Person A owns policy/training, Tofa owns ROS/navigation/safety, and the team shares recording and integration. [Proposal summary and responsibilities](PROJECT_SPEC.md) |
| Requested classroom demonstration | Save the starting pose, sweep −180° then +180°, detect black boxes, select the closest confirmed box, stop at a 0.65 m stand-off and return to the saved pose. The current course executes four measured 45° steps in each direction and checks known free space, ambiguity and arrival. Its 3 m radius is measured in the map from the saved home pose. Search is a bounded sweep from home. General room exploration with a target behind an occluder is a further capability. [Course implementation](../testing/integration/final_course.py) · [ROS action client](../testing/integration/final_mission.py) |
| Three-phase status | **1 · Platform and benchmark:** working on the robot with the externally fine-tuned Stanford checkpoint. Authors’ original baseline is outstanding. **2 · Commission, collect, train:** active. Recorder and fitting pipeline have synthetic validation. Chassis commissioning, actual demonstrations and project fine-tuning remain open. **3 · Physical comparison:** planner, metrics and rehearsals exist. Repeated matched physical trials remain open. [Three-phase record](PROGRESS.md#three-phase-project-status-after-exp_rear_target_024) · [Trial design](../testing/evaluation/APPROACH.md) |

### From the original assignment to the current branch

| Stage | What was actually exercised | Evidence to open |
|---|---|---|
| Recovery and provenance | Inventoried the two PDFs, prior assignment/lab archives and backup on the original machine. Historical runs supplied mapping, waypoint and odometry references. Recorded robot, software, device, model, input and ownership identities. | [Reference inventory](REFERENCE_INVENTORY.md) · [Environment audit](ENVIRONMENT_AUDIT.md) · [Code and credit](TEAM_CONTRIBUTIONS.md) |
| Real model and edge performance | The Stanford Mobiπ LeLaN checkpoint emitted 24 linear/angular velocity pairs for RGB plus text on the Jetson. In matched decoded-RGB/prompt-to-CPU-action benchmarks the FP32 mean/p95 was 58.26/60.79 ms and FP16 autocast was 53.82/57.11 ms. Both produced the annotated initial bearing in 4/8 image/prompt cases. TensorRT, caching, memory and parity measurements have separate timing scopes. | [Timing blocks and comparisons](benchmark_results/README.md) · [Weights, source revisions and hashes](model_manifests/lelan.md) · [FP16 engine experiment](experiments/EXP_EDGE_20261211_ONNX/procedure.md) |
| Physical sensors and policy | Dabai capture attempts timed out until a supported MJPEG profile delivered a real image. The Tmini Plus supplied scans with the 230400-baud classroom profile. Mahmoud measured wheel-to-object distances. A later live RGB/LiDAR stream produced eight timely LeLaN decisions, all STOP. A same-frame chair detector scored 0.256 against a 0.50 threshold. | [Sensors and GUI chronology](SESSION_RECORD_2026-12-11.md) · [Eight decisions](experiments/EXP_STREAM_021/procedure.md) · [Target check](experiments/EXP_TARGET_019/results.md) |
| Safety and data pipeline | Isolated replay exposed a weakness on invalid scans. The downstream validity interlock and stamped guard rejected unsafe/stale inputs in fixtures. A patched driver emitted a final zero packet and shut down cleanly on a pseudo-terminal. The six-topic recorder, grouped splits, masked training and reload ran on synthetic trajectories. | [Interlock](experiments/EXP_STOP_INTERLOCK_012/procedure.md) · [Driver shutdown](experiments/EXP_ROUTE_020/shutdown.md) · [Dataset contract](dataset_manifests/README.md) · [Training fixture](experiments/EXP_MASKED_TRAIN_001/procedure.md) |
| Mapping and navigation rehearsals | SLAM and Nav2 generated maps and detours in a synthetic room. Four historical classroom waypoints were replayed with simulated tracking. The final signed turn/approach/return rehearsal used synthetic poses and action servers. A separate stationary hardware capture resolved one visible box surface at 2.183 m. | [Integration 025](experiments/EXP_INTEGRATION_025/procedure.md) · [Search 026](experiments/EXP_BOX_RETURN_026/procedure.md) · [Historical patrol 027](experiments/EXP_ARCHIVE_PATROL_027/procedure.md) · [RGB-D 028](experiments/EXP_NEAREST_028/procedure.md) |
| Live dashboard and transport | ROS Jazzy and Foxy on one domain produced a DDS deserialization crash. Separating them restored RGB-D; the scanner also needed a compatible native receiver. A private socket carries stamped sensor samples to the Foxy viewer/observer and detector observations back to Jazzy. A 70 s run delivered 640 scans and 177 detector messages, 139 distinct matched observations, one loss and recovery. The last detection was 727.5 ms old against a 250 ms budget. | [Launch, domains and failure history](experiments/EXP_FINAL_029/procedure.md) · [Measured windows](experiments/EXP_FINAL_029/stationary-sensors.json) |
| Final operator run and diagnosis | Mahmoud's terminal showed 35 distinct aligned observations in the last pasted health window. The forward view showed a dark case. On five later real RGB-D frames the model proposed a box in that region, but only 20.7–28.5% of the central pixels passed the darkness test; the gate requires 50%. All five full-frame candidates were rejected. A separate 42-scan sample localized close returns to the rear and right. | [Detector measurements, controls and thresholds](experiments/EXP_DIAG_030/detector.md) · [Sector analysis and repeat command](experiments/EXP_DIAG_030/procedure.md) |

### First decisions for the next session

1. **Start with the branch and a concrete task.** Verify the checkout using section 1. On a different machine, reproduce the portable evidence in section 2 before assuming local assets or hardware exist. The two official requirements documents govern grading. The complete operating brief, decisions made in chat, named test approvals and publication scope are indexed below. [Operating brief](PROJECT_OPERATING_SPEC.md) · [Decision history](SESSION_RECORD_2026-12-11.md) · [Approval record](TEST_APPROVALS.md)
2. **For the visible-box miss, work on identification first.** Native proposals scored 0.1041–0.1373, above the 0.10 score cutoff. Their estimated median surface ranges were 3.368–3.371 m from the camera. The accepted-candidate list was empty. Increasing image scale alone did not pass the darkness rule. Evaluate a lighting-robust discriminator against independent box-present and box-absent scenes, including screens and chairs. Preserve separate metrics for proposals, accepted detections and valid ranges. The 3 m course limit uses mapped target distance, so this optical measurement alone cannot determine course eligibility. [Diagnostic evidence](experiments/EXP_DIAG_030/detector.md) · [Detector filters](../testing/integration/box_detector.py)
3. **For the turn stop, locate the surfaces before changing geometry.** In scanner coordinates, 41/42 scans had a return within 6.5 cm in the ±22.5° sector around directly behind. The right-sector minimum was 22.9–25.7 cm in every scan. The full-turn stop is 40 cm. Inspect the scanner plane on this unit, record the mount and surroundings, and repeat the sector check after documenting any scene change. The earlier baseline/panel test at an entered 60 cm was inconclusive. The scanner data alone cannot identify chassis parts or obstacles. [Current sector data](experiments/EXP_DIAG_030/scan-sectors.json) · [Rear landmark trial](experiments/EXP_REAR_TARGET_024/procedure.md)
4. **For motion, coordinate the chassis and localization work with Tofa and Mahmoud.** Establish the independent local stop and measure braking and command-loss behavior in the supervised, contained setup. Verify the base's exclusive guarded input, wheel odometry, stop heartbeat and mount transforms. Then bring up mapping and Nav2 on the course domain and verify `map → base_link` and the camera transform at acquisition time. The base driver enters commanded mode on startup. A new motion-capable procedure requires Mahmoud beside the robot and a fresh confirmation for that run. Stationary sensor/compute work has standing approval. [Unit-specific commissioning](analysis/chassis_stop_readiness.md) · [Physical dependencies and launch order](experiments/EXP_FINAL_029/procedure.md#physical-dependencies-and-supervision)
5. **In parallel, resolve the academic baseline and dataset.** Mahmoud confirmed he could not obtain the authors’ original single-frame weights. Person A/course staff can establish a verifiable source or formally approve a substitute. Once supervised teleoperation and label provenance are validated, record and audit one complete demonstration before collecting 30–60, freeze trajectory-level splits, train, optimize and score matched held-out trials. The black-box demo uses NanoOWL, registered depth and Nav2. Its success criterion differs from testing a learned LeLaN approach on held-out objects. [Academic gaps](REQUIREMENTS_TRACEABILITY.md) · [Per-trial metrics](../testing/evaluation/APPROACH.md)
6. **Keep the evidence portable.** Publish reviewed code, documentation and compact numerical records to `origin/Mahmoud_Dev`. Keep the five original supplied inputs, classroom photos, raw camera frames, weights, credentials and private backups local. A future Codex can maintain the same progress log and presentation by linking each new claim to a dated experiment, its inputs, conditions and measured result. [Publication procedure](#publish-the-next-completed-milestone) · [Slide evidence and attribution](PRESENTATION_EVIDENCE.md)

### Operator commands on the original Jetson

Use the private checkout. In one robot terminal start the viewer only if nothing is listening on robot loopback port 8766. In a separate robot terminal start the bounded stationary sensor stream. Leave the viewer and stream terminals open during observations.

```bash
cd /home/student/limo_nav_mahmoud_session
if ss -lntH 'sport = :8766' | grep -q .; then
    echo 'Port 8766 is already in use. Open the existing viewer.'
else
    bash testing/integration/live_view.sh --domain 16 --snapshot
fi
```

```bash
cd /home/student/limo_nav_mahmoud_session
LIMO_SENSOR_SECONDS=300 bash testing/integration/final_test.sh sensors
```

Open `http://127.0.0.1:18766/` on the laptop through the existing forward to robot port 8766. With a new SSH connection, forward remote port 8766 in VS Code or create the tunnel **from the laptop** using the SSH host from that connection. Native sensor and navigation components use loopback Jazzy domain 93; the dashboard and observer use Foxy domain 16. The LiDAR plot can update while room map, odometry and plan are waiting for publishers. Read the acquisition age in each panel. Use a third robot terminal for the two diagnostics below. Each can return status 2 while a dependency or turn veto is active, so run each on its own line. [Full operator runbook, including laptop tunnel](experiments/EXP_FINAL_029/procedure.md)

```bash
cd /home/student/limo_nav_mahmoud_session
bash testing/integration/final_test.sh clearance
bash testing/integration/final_test.sh check
```

The last `check && mission` stopped at `check`. The ROS localhost deprecation warning was informational. The reported blockers were the collision-monitor lifecycle, exclusive mux/watchdog/guard route, speed/turn limits and guard timeout, Nav2 navigate/spin actions, room occupancy map, `lidar_stop`, wheel odometry, map-to-base TF, registered observations with acquisition-time TF, and local stop status. The handheld remote and the dashboard cannot supply those interfaces. Find the supervised motion commands and the six-package private overlay in the [final-test runbook](experiments/EXP_FINAL_029/procedure.md).

## 1. Find the correct checkout

A new terminal or Remote-SSH window on the **same Jetson** can reuse the files on its disk. The previous shell's environment, current directory, GUI session and running processes are session-specific. On a **different computer**, start with the published Git branch and replay the numeric records. GPU inference, camera capture and chassis work each require additional hardware or assets. Use your existing authorized SSH access or the lab's current connection instructions. Credentials and connection endpoints belong with the lab.

On the December test Jetson the private checkout was `/home/student/limo_nav_mahmoud_session`. The separate `/home/student/limo_nav` checkout held the five original supplied files and was used by other sessions. Both checkouts share the host's devices and Docker daemon. Open the private checkout in your IDE. Run the following in a fresh shell on that host.

```bash
cd /home/student/limo_nav_mahmoud_session
hostname
id -un
pwd -P
stat -c '%U %a %n' .
git rev-parse --show-toplevel
git branch --show-current
git remote get-url origin
git status --short --branch
git worktree list
git log -1 --format='%H %s'
```

The expected host for the recorded hardware is `limo003367`, the local worktree owner was `student`, the branch is **`Mahmoud_Dev`** with that capitalization, and the repository is **`https://github.com/mahmoud-oscar-tofa/limo_nav.git`**. Preserve local changes and any occupied workspace. The earlier published base `2c283be2e0b202f9082fa290ce66c932dfc38791` appears in the historical prechecks. To find the current published revision, compare the first field from the remote query with the local HEAD. If they differ, examine local work and the remote history before deciding which tree to work in.

```bash
git ls-remote --heads origin refs/heads/Mahmoud_Dev
git rev-parse HEAD
```

On a different authorized computer, or when the only existing checkout is occupied, create a private clone in a new directory. A newly generated parent avoids collisions. This fetches the project source and published numeric evidence and leaves the branch selected. Run all subsequent commands from its root.

```bash
resume_parent=$(mktemp -d "$HOME/limo-nav-resume.XXXXXXXX")
git clone --branch Mahmoud_Dev --single-branch https://github.com/mahmoud-oscar-tofa/limo_nav.git "$resume_parent/project"
cd "$resume_parent/project"
git branch --show-current
git status --short --branch
git log -1 --format='%H %s'
```

Some **private ROS fixtures** also read the team's safety YAML from a historical Git object. The three portable replay checks below work without that object. To reproduce EXP_REARM_015 from a single-branch clone, acquire the team ref **in your private clone** if the object is absent. This fetch leaves the working branch and teammates' worktrees intact. Verify the pinned file before running the isolated test. EXP_STOP_DDS_011 and EXP_STOP_INTERLOCK_012 accept a repository path containing the same object. [Fixture inputs](experiments/EXP_REARM_015/procedure.md)

```bash
team_yaml=31eccddbd87135e599020cf522773e7e8b20f2d9:source/limo_safety/config/collision_monitor.yaml
if ! git cat-file -e "$team_yaml"; then
    git fetch origin refs/heads/source-limo_safety
fi
git cat-file -e "$team_yaml"
```

## 2. Verify evidence before starting services

These commands read repository files. A workstation with Python 3.8+ can use them without model weights, a robot connection, a ROS graph or a GPU. Python's default assertion checks must be enabled.

```bash
python3 -B PROJECT_RECOVERY/experiments/EXP_DIAG_030/verify.py
python3 -B PROJECT_RECOVERY/experiments/EXP_TARGET_019/verify.py fixture live-20261211T122615Z
python3 -B PROJECT_RECOVERY/experiments/EXP_STREAM_021/verify.py \
  PROJECT_RECOVERY/experiments/EXP_STREAM_021/live-20261211T123010Z-82q3cr1p
python3 -B PROJECT_RECOVERY/experiments/EXP_SOURCE_017/replay.py | sha256sum
```

Experiment 030 prints five distinct frames, zero accepted boxes in 25 views, 41 rear short-return scans out of 42 and `operator_mission_started: false`. Expected results for the earlier checkpoints are `fixture verified` and `live-20261211T122615Z verified` for 019, eight timely decisions, 51 accepted scans and zero publications for 021, and SHA-256 `c09348e7f90dd3614a8bc37b0c47298751c84010604f37c1816bbf3f72b32f23` for 017. The replay uses the original logged scan arrivals and decision times. It cannot supply fresh observations or reconstruct the discarded pixels. [019 verification](experiments/EXP_TARGET_019/verify.py) · [021 verification](experiments/EXP_STREAM_021/verify.py) · [Three cold starts and their replay](experiments/EXP_SHADOW_014/reproduce.md)

For the full file-based regression suite on the same Jetson, reuse the private packages from the previous session. On a different machine use its own compatible private package environment. Count reported test cases and check for skipped MCAP coverage before comparing totals. An earlier publication checkpoint passed 113 tests. The course sensor checkpoint later passed 136. Consult the current [end-of-day test record](test_logs/20261211-handoff-verification.md) for the suite totals, environment and changes since those runs. [Dependencies](DEPENDENCIES.md) · [Publication test transcript](test_logs/20261211-publication-tests.txt)

```bash
source /opt/ros/foxy/setup.bash
PYTHONPATH="/home/student/.local/share/limo-nav-offline-20261211/packages:${PYTHONPATH}" \
  bash PROJECT_RECOVERY/scripts/run_offline_tests.sh
```

## 3. Recover external assets when a task needs them

| Resource | Location on the December Jetson | Recovery on a different host |
|---|---|---|
| Five original supplied references | `/home/student/limo_nav` held the two PDFs, two named ZIPs and the extensionless ZIP. | Keep these originals at their local location as Mahmoud requested. Their filenames, sizes and checksums are in the [reference manifest](evidence/references/sources.json). Most published evidence can be replayed independently. Work requiring original content needs access to a separately authorized local copy. |
| Original source weights for the executed model | `/home/student/limo-edge-artifacts.vaDkd2GH/lelan_finetuned.pth`. The same parent holds the pinned LeLaN and CLIP trees, private deps and public benchmark inputs. | The [model manifest](model_manifests/lelan.md) gives the Stanford download, full hash, sizes, pinned source revisions and preparation commands. This checkpoint was already fine-tuned outside the project. Mahmoud did not have the authors' original single-frame weights. The authors' baseline and this project's real-data fine-tune remain open. |
| Compact CLIP FP32 text encoder | `/home/student/.local/share/limo-hybrid-profile.vwga5JqU/text-eager/clip_text_fp32.pth` | Re-export the eager text state dictionary from the verified source weights and check parity. The earlier CPU-traced TorchScript artifact failed on CUDA. [Compact export and comparison](experiments/EXP_HYBRID_MEMORY_002/procedure.md) |
| Target-specific visual/action TensorRT engine | `/home/student/limo-edge-artifacts.vaDkd2GH/exports/try2/lelan.fp16.plan`; `lelan.onnx` is alongside it. | Follow the [opset 16 export and engine recipe](experiments/EXP_EDGE_20261211_ONNX/procedure.md), rebuild for the destination GPU/runtime and compare full action horizons on fixed inputs. Record hashes for the new build and use a new reviewed experiment for changed pins. |
| Archived YOLO26n ONNX and ORT | `/home/student/.local/share/limo-nav-reference-review-i5_gflxg/backup/Labo_ROS_Mahmoud_Tofa_Oscar/saved_image_test/detector.onnx` and `/home/student/.local/share/limo-nav-offline-20261211/packages` | The [archive manifest](ARTIFACT_MANIFEST.md) identifies the detector inside the private historical backup. See the [019 detector runner](experiments/EXP_TARGET_019/detector.sh) for its exact mounts. The archived detector gives bounding-box candidates; the separate Stanford policy predicts actions. |
| Input images, demonstrations and labels | Live RGB from these captures was processed in memory and discarded. Historical reference footage remains with the private original materials. | Logs preserve hashes, LiDAR ranges, scores, timing and predicted velocity pairs. The real 30–60-trajectory project dataset still needs collection. For development, regenerate the synthetic fixtures documented in the [dataset contract](dataset_manifests/README.md) and [training rehearsal](experiments/EXP_MASKED_TRAIN_001/procedure.md). |
| ROS, GPU and camera runtime | The measured system was an aarch64 Orin Nano, L4T 35.4.1, CUDA 11.4 and TensorRT 8.5.2. The system interpreter was Python 3.8.10. Jazzy ran in classroom/school containers and GPU inference in a separate NVIDIA-runtime image. | Inspect the [platform compatibility matrix](ENVIRONMENT_COMPATIBILITY.md) and [exact images, units and devices recorded before 021](experiments/EXP_STREAM_021/live-20261211T123010Z-82q3cr1p/precheck.json). Inventory available images with `docker image ls --no-trunc` and active containers with `docker ps` on an authorized host. An equivalent classroom stack on another machine requires access to the matching images or a separately validated compatible build. |

To verify the four principal binaries in place on the recorded Jetson, run the following. All four paths and digests were checked while preparing this handover. This is a read of ordinary files.

```bash
sha256sum --check <<'DIGESTS'
654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48  /home/student/limo-edge-artifacts.vaDkd2GH/lelan_finetuned.pth
020b4a47d81ed869a183ef3b78c382da3d894fcb18da5cd4477f05223a60cafa  /home/student/.local/share/limo-hybrid-profile.vwga5JqU/text-eager/clip_text_fp32.pth
a96727c4667b6ec8c1fc2c0f84d75ed788def1e5e6bb90e19ca1a282fe1d91d0  /home/student/limo-edge-artifacts.vaDkd2GH/exports/try2/lelan.fp16.plan
43449de95b7c7ccf81203966c61f482c57e9c3e40982603af84bd728e08be5bc  /home/student/.local/share/limo-nav-reference-review-i5_gflxg/backup/Labo_ROS_Mahmoud_Tofa_Oscar/saved_image_test/detector.onnx
DIGESTS
```

The policy launcher accepts `ARTIFACTS` and `TEXT_SOURCE` to locate existing verified assets. The detector launcher and camera/scanner prechecks include paths and identity checks tied to the measured host. The stored procedures include source hash checks. When porting, keep the original evidence intact, identify the new machine and mounts, record the changed sources, and exercise the device-free fixture before its stationary hardware run. Do not copy entire home directories, account configuration, private footage or weights into the Git checkout. [Policy entry point](experiments/EXP_SHADOW_014/policy.sh) · [Stream procedure and fixture](experiments/EXP_STREAM_021/procedure.md)

### Local recovery snapshot

The snapshot taken immediately after stationary commissioning is a fallback for the December lab system. It contains 810 source/evidence members including 246 checked files from the recent experiments. Its recorded Git base was `2c283be2e0b202f9082fa290ce66c932dfc38791`; it also includes the then-uncommitted commissioning work. It predates the new SSH and presentation documentation and the completed driver identity record. The newer publication snapshot with both guides and the published revision is in `/home/student/.local/share/limo-published-handover.AIk6fU6B/` on the original Jetson. Its SHA-256 is `135b8d53a7f182a8a9f3200f7087fa673a5c96d2e0d67cc8ebac35ba10a0ca0b`. This backup and its receipts reside on the same physical disk. The published branch is the route to portable source/evidence when that disk is unavailable.

```bash
snapshot_dir=/home/student/.local/share/limo-stationary-integration-recovery.TecZl5Mf
python3 -B PROJECT_RECOVERY/scripts/backup.py verify "$snapshot_dir/stationary-commissioning.tar.gz"
```

Use the published checkout as the working tree. For older states, verify the archive with trusted code, extract only into a new private staging directory and compare against its historical base. The [setup guide](SETUP_GUIDE.md) describes the restoration sequence.

## 4. Decisions that carry forward

| Topic | What the next session should inherit |
|---|---|
| Camera | The generic camera capture and the 320×240 YUYV attempt timed out. The Dabai DC1 worked at 640×480 MJPEG, 30 Hz. Buffer 0 could already be about 264 ms old at dequeue. Four MMAP buffers, fresh queue structures, a warm selector and validated JPEG decoding gave repeatable fresh samples. [First-buffer failure and three integrations](experiments/EXP_SHADOW_014/results.md) · [Cadence comparison](experiments/EXP_RGB_STREAM_016/procedure.md) |
| LiDAR and scene | The generic 115200-baud profile produced zero scans. The 230400-baud classroom Tmini Plus profile worked. The black box was placed ahead and the wall was on the left. Mahmoud measured **0.95–1.00 m to the box** and **0.35–0.40 m to the wall from the wheels** and accepted these references. Central scan medians were 1.080 m ahead and 0.500 m left. These distances refer to different origins. The automated landmark check remained inconclusive. [LiDAR result](experiments/EXP_SCAN_008/live-20261211T112332Z-5rw73q2y/outcome.md) · [Scene disposition](experiments/EXP_SCAN_009/live-20261211T113520Z-2yzahwos/outcome.md) · [Forward-camera preview](experiments/EXP_GUI_013/live-20261211T120058Z-97_erodf/outcome.md) |
| Target selection | LeLaN emitted 24 finite action pairs for “chair” on each of eight streamed samples. The accepted action count was zero. One weak right-edge detector candidate on sample 3 scored 0.256; zero exceeded the preset 0.50 threshold. The detector result arrived 32.28 ms after that sample's policy/scan decision. No independent chair label was available. [Chronology and decisions](experiments/EXP_STREAM_021/procedure.md) |
| Timing and coverage | Each result preserved the original camera timestamp and RGB hash. At decision time both sensor ages had to be ≤250 ms and absolute camera/first-ray LiDAR skew ≤50 ms. Six samples were timely at first evaluation; two waited for the next scan. The largest observed skew was about 49.84 ms. Each requested a turn into unobserved space. Eight sampled decisions spanned 2.211 s, and the 51 scans came from one five-second lease. [Raw timing and coverage](experiments/EXP_STREAM_021/live-20261211T123010Z-82q3cr1p/verified.json) |
| Software command route | The stock Nav2 monitor passed nonzero requests on all-invalid scans. The independent validity interlock produced zero in an isolated test. The stamped guard rejected pre-rearm and duplicate input; the source adapter retained camera generation time. [Original finding](experiments/EXP_STOP_DDS_011/procedure.md) · [Interlock](experiments/EXP_STOP_INTERLOCK_012/procedure.md) · [Rearm](experiments/EXP_REARM_015/procedure.md) · [Source binding](experiments/EXP_SOURCE_017/procedure.md) |
| Stock chassis driver | A private pseudo-terminal captured the expected motion/zero bytes from the actual classroom executable. SIGINT exposed a shutdown abort. A disposable patched build sent a final zero packet and exited 0. The installed chassis driver and firmware were outside that patch test. Wheel response, braking distance and behavior on forced process loss remain open. [Patch, failure history and final run](experiments/EXP_ROUTE_020/shutdown.md) |

## 5. Continue from the remaining work

1. **If tomorrow's machine has only the repository**, verify 019/021 using section 2 and work on report writing, dataset tooling, timing analysis, coverage geometry and target-evidence evaluation. The [experiment index](EXPERIMENT_INDEX.md), [results](RESULTS.md), [requirements matrix](REQUIREMENTS_TRACEABILITY.md) and [attribution record](TEAM_CONTRIBUTIONS.md) give the decision trail.
2. **If tomorrow's machine reaches the original robot**, inventory existing devices, owners and running services using read-only checks. Compare them to the stored precheck and avoid taking over an occupied camera or controller. The operator permits autonomous chassis-stationary camera/LiDAR observation and isolated compute when the procedure has no path to chassis actuation. Record a fresh attempt ID, scope, precheck, observations and release checks. Historical approvals and old sensor path names do not establish today's ownership. [Safety procedure](SAFETY_PROTOCOL.md) · [Operator amendments](TEST_APPROVALS.md)
3. **Before any drive-capable startup or wheel command**, acquire unit-specific evidence for the independent local stop or firmware command-loss timeout, arrange a contained bench setup, and predeclare the bounded test and stop criteria. Ask Mahmoud to watch and explicitly confirm readiness for that motion procedure. Motor wiring, installed driver identity, available stop and environment require on-site confirmation. A read-only session can prepare the protocol or investigate the timestamped, guarded route while physical prerequisites are pending. [Chassis readiness](analysis/chassis_stop_readiness.md)
4. **For the academic comparison**, the LeLaN authors' original single-frame artifact remains inaccessible to Mahmoud, and the Stanford checkpoint is an external fine-tune. Coordinate with Person A/course staff to locate the baseline or document an approved deviation. Collect the 30–60 supervised real demonstrations only after motion commissioning. Preserve complete trajectory splits, compare the required pretrained/local fine-tune/optimized configurations under matched conditions, and report missing performance metrics as open. [Project scope](PROJECT_SPEC.md) · [Team responsibilities](TEAM_CONTRIBUTIONS.md) · [Trial design](../testing/evaluation/APPROACH.md)
5. **At a new result or handover**, write the raw numeric evidence, failure and retry history, exact configs/hashes, inputs, validation and explicit limitations. Update the experiment index, results, progress, roadmap, this handover and the presentation evidence. Publish reviewed code and compact documentation to the exact authorized branch under the current [operating agreement](../AGENTS.md). Keep the original references, local credentials, recordings, model binaries and machine backups on approved local storage.

## Publish the next completed milestone

Update the dated progress entry and the experiment's raw numeric result, limitations and reproduction command. If the result changes a presentation claim, update its row and citation in the [presentation guide](PRESENTATION_EVIDENCE.md) in the same commit. If setup, dependencies or next steps change, update this runbook. Stage the reviewed project paths in the private checkout. The following file-only checks inspect the staged blobs and, after committing, every outgoing commit on the authorized branch.

```bash
python3 -B PROJECT_RECOVERY/scripts/check_publication.py
git diff --cached --stat
# After the reviewed commit, refresh origin/Mahmoud_Dev and check the outgoing range.
git fetch origin Mahmoud_Dev
python3 -B PROJECT_RECOVERY/scripts/check_publication.py --range origin/Mahmoud_Dev HEAD
git push origin HEAD:refs/heads/Mahmoud_Dev
git ls-remote --heads origin refs/heads/Mahmoud_Dev
git rev-parse HEAD
```

Compare the two final commit IDs. Some SSH logins have anonymous HTTPS read access only. This publication used the authorized GitHub connector, with the staged tree ID checked against the GitHub tree and a fast-forward update of the same branch. An authorized contributor can also use their existing Git login. Keep credentials outside the checkout and all project documentation. [Publication scope and original files](SESSION_RECORD_2026-12-11.md)

### Live viewer on 11 December, 21:46 local time

Open the forwarded laptop port 18766 for robot loopback port 8766. The camera supplies periodic 640 × 480 frames. Select **Capture local LiDAR map** for a stationary scan. Camera acquisition pauses while the scanner runs and resumes automatically. Select **Detect black box in current frame** to analyze a single snapshot. The result remains on that frame as the forward camera updates. The ROS occupancy map, odometry and navigation panels each require their own publisher on domain 16.

In the failed attempt ending in `rwxsadeg`, the device check found the camera busy as a preview overlapped a local scan request. The viewer now serializes access through the scanner release check. The repeat on limo003367 ending in `fn8w2i50` passed the device checks before and after capture and collected 51 scans. The displayed scan contained 198 returns within the grid. The driver logged startup checksum errors. One concurrent detector request returned zero candidates, with the input frame 25.93 seconds old at completion. Raw scanner logs remain on the robot under `PROJECT_RECOVERY/experiments/EXP_SCAN_WIDTH_023/live-view-*`.

The [November classroom patrol replay](experiments/EXP_ARCHIVE_PATROL_027/procedure.md) is a device-free navigation regression that uses the local lab ZIP and current Nav2 planner. Use its four leg results when changing footprint handling or return-home planning.

**Repeated sensor observations.** On the laptop's forwarded dashboard, reload the page and select **Monitor detection and local LiDAR for 2 minutes**. Keep the tab visible. The viewer requests both observations at most once per 35 seconds each, when their inputs are available. An active ROS scan takes precedence over direct scanner capture. A previous image stays visible and is labeled while its replacement is processing. Hiding the tab or choosing **Stop monitoring** ends repeat requests. A capture already in progress finishes normally. A direct scan gives a robot-relative view. The ROS occupancy map still requires a room-map publisher. The box rehearsal runs on an isolated ROS graph with simulated motion and zero wheel commands.

For the closest detected box, use **Measure nearest box** in the [live viewer procedure](experiments/EXP_NEAREST_028/procedure.md). The camera-only measurement reports range and renders a green rectangle. The December dashboard observation returned 2.183 m for the dark case and took 27.54 s. It is a stationary inspection.

**Physical course preparation.** The [final test runbook](experiments/EXP_FINAL_029/procedure.md) lists the exact checkout, private overlay, read-only readiness command, signed sweep, nearest-box selection and independent stop prerequisites. The mission client and GPU observer are available. The physical graph remains uncommissioned.
