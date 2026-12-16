# Final runbook: does the robot move as expected?

This runbook takes LIMO-NAV from "software verified" to the proposal's physical results. It adds four tools, all tested only in software. Nothing in this runbook has moved a real robot yet. The same commands have been run against [the simulated robot](../simulation/README.md), where all seven motion checks pass.

| Tool | What it does | Tested how |
| --- | --- | --- |
| [`code/motion_check/`](../code/motion_check/) | Eight short acceptance tests that send capped commands through the robot's existing safety chain and score the wheel odometry | 14 scoring tests; 6 end-to-end runs against a simulated mux, guard, chassis and LiDAR, which catch an inverted turn, a missing watchdog and a missing LiDAR stop; also run inside the Jazzy image |
| [`code/vla_drive/`](../code/vla_drive/) | Live LeLaN bridge: camera + text → policy server (GPU container) → governor → `/nav/vla_cmd_vel`. Shadow mode by default | 11 governor tests; real checkpoint on this Jetson's GPU (29 ms inference, 39 ms round trip); shadow and drive runs against the simulated robot |
| [`code/demonstrations/record_demo.sh`](../code/demonstrations/record_demo.sh) | Records one teleop demo as MCAP, publishes the instruction text, adds the index row and refuses incomplete recordings | Recorded all 6 streams from the simulated robot; `prepare.py` decoded the result |
| [`code/demonstrations/run_pipeline.sh`](../code/demonstrations/run_pipeline.sh) | Index → dataset → pretrained score → fine-tune → fine-tuned score → comparison table | Full run on 8 synthetic recordings on the GPU |

`code/run_in_stack.sh` runs the ROS tools in a Jazzy container on the robot stack's DDS graph. The default, `LIMO_STACK=limo-nav`, joins the private Docker network and discovery server of `~/limo_nav/source/limo_docker`, the stack that runs on LM-003367. Host ROS tools cannot see that stack. `LIMO_STACK=host` is for this repository's own host-network services.

The tools check the route `twist_mux` → `collision_monitor` → `/cmd_vel` → `limo_base` (`--profile limo-nav`, the default). Use `--profile classroom` for the course route that ends in `cmd_vel_guard` → `/cmd_vel_safe`. **The limo-nav route has no speed cap**: whatever a source requests reaches the wheels, reduced only inside the slowdown zone. The test tools and the LeLaN governor limit their own commands; the gamepad, web app and Nav2 do not.

Rules for every robot step: follow [the safety protocol](../PROJECT_RECOVERY/SAFETY_PROTOCOL.md). One test per command. The operator stands beside the robot with the independent hardware stop. **Any FAIL stops the ladder** until the cause is understood. Keep every JSON report, including failures.

## Settings used below

```bash
cd <folder that contains code/run_in_stack.sh>  # this branch's checkout on the robot
export ROS_DOMAIN_ID=16                        # LM-003367 course profile; check against the running stack
export OUT=~/motion-checks
export EDGE_ASSETS=~/limo-edge-artifacts.vaDkd2GH
export CHECKPOINT_SHA256=654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48
```

## Step 0 · Offline checks (no robot)

```bash
source /opt/ros/foxy/setup.bash && export ROS_DOMAIN_ID=97 ROS_LOCALHOST_ONLY=1 PYTHONPATH=$PYTHONPATH:$HOME/limo-mcap-deps
for s in code/motion_check code/vla_drive code/edge_benchmark code/edge_deploy code/demonstrations testing/evaluation testing/replay; do python3 -B -m unittest discover -s $s -q; done
```

Expected result: every suite reports OK. The motion-check fixture tests take about 90 s. The two bridge end-to-end tests skip unless `VLA_TEST_SOCKET` and `VLA_TEST_JPEG` are set.

## Step 1 · Stationary checks (stack running, no motion command)

Start the lab stack its own way (`setup.sh` in `~/limo_nav/source/limo_docker`). Make sure no mission is running and nobody is using the gamepad or web app. None of these commands creates a velocity publisher.

```bash
bash code/run_in_stack.sh code/motion_check/list_topics.py
```

Write down the real names for the camera (`CompressedImage`), scan, odometry, teleop input and VLA input. If they differ from the defaults, pass `--input-topic`, `--odom-topic`, `--scan-topic` and `--image-topic` in every command below.

```bash
bash code/run_in_stack.sh code/motion_check/motion_check.py preflight --out /out
```

Expected: `PREFLIGHT OK`. If it reports a return closer than 0.15 m straight ahead, stop: on 16 December 2026 an earlier driver start on LM-003367 published a scan whose angle 0 showed only the robot's own body (3-10 cm), so the collision monitor would have guarded the wrong side. **Check the direction by hand after every driver change:** hold a box about 0.5 m in front of the robot and rerun preflight; `front_m` must drop to about 0.5. This confirms fresh odometry and scans, a stationary robot, `twist_mux` on the input, and `cmd_vel_guard` as the only publisher to `limo_base`.

```bash
bash code/run_in_stack.sh code/motion_check/motion_check.py idle --out /out
```

Expected: `idle: PASS`. Nothing moved the robot for 3 s.

## Step 2 · Motion acceptance ladder

Run `forward` and `command-loss` **on the wheel stand** first (wheels off the ground). Then run all of them on the floor, in this order, with more than 1 m free ahead (the tests need 0.8 m). Each command asks you to type the host name before it publishes anything.

| # | Command | PASS means |
| --- | --- | --- |
| 1 | `bash code/run_in_stack.sh code/motion_check/motion_check.py forward --out /out` | Moves 0.06–0.14 m forward (nominal 0.10), drifts ≤ 3 cm sideways, turns ≤ 0.10 rad, peak ≤ 0.11 m/s, stops ≤ 0.5 s after zero, coasts ≤ 3 cm. On the floor, enter the tape-measured distance; odometry must agree within max(2 cm, 15%). |
| 2 | `speed-cap` is refused on this stack | There is no speed cap to test, and it would really drive at 0.20 m/s. Only for `--profile classroom` |
| 3 | `... motion_check.py command-loss --out /out` | Commands simply stop arriving. Wheels stop ≤ 0.8 s after the last command without any zero (guard timeout 0.5 s) and coast ≤ 5 cm |
| 4 | `... motion_check.py turn-left --out /out` | +z turns **left** (counter-clockwise), +0.36 to +0.84 rad, ≤ 5 cm translation. Needs the chassis in differential (four-wheel) steering mode |
| 5 | `... motion_check.py turn-right --out /out` | −z turns right, −0.36 to −0.84 rad |
| 6 | `... motion_check.py lidar-block --out /out` | With a box 0.17–0.24 m ahead of the LiDAR, a forward request moves ≤ 2 cm |
| 7 | `... motion_check.py lidar-approach --out /out` | With a box 0.60–0.90 m ahead of the LiDAR and forward requested at 0.05 m/s for up to 30 s, the robot slows, stops for ≥ 1 s, and the nearest front return ends between 0.20 and 0.30 m |

The runner aborts and sends zero on its own if measured speed exceeds 0.13 m/s, travel exceeds the test's distance limit, any return comes within 0.15 m in front, data goes stale, or you press Ctrl+C. Reports go to `$OUT/<time>-<test>.json`.

Tests 6–7 check the **downstream** stop: the collision monitor, or whatever the stack uses. If they fail, the robot has no LiDAR stop on the teleop path. The VLA bridge still has its own LiDAR stop at 0.40 m, but don't record demonstrations until this is resolved.

## Step 3 · Demonstrations and training

Record each demo while someone drives with teleop. Use a new trajectory id each time. Use the same group id for clips of the same setup (object placement plus start pose).

```bash
DEMOS=~/demos bash code/demonstrations/record_demo.sh d01 bottle-A "go to the bottle in front and stop"
```

The script prints a message count per topic. It refuses to index a recording that has no camera, teleop or instruction messages. Aim for 30+ demos across at least 7 groups. With 7 groups, the split is about 5 / 1 / 1 groups for train / validation / test.

```bash
EDGE_ASSETS=$EDGE_ASSETS MCAP_DEPS=~/limo-mcap-deps INDEX=~/demos/index.csv RUN=~/demo-runs/run-01 \
    bash code/demonstrations/run_pipeline.sh all
```

This prints the pretrained-vs-fine-tuned held-out table (first-action and horizon MAE) and writes `comparison.json`. **Stop the policy server first.** The Jetson has 8 GB, and running both got the server killed (exit 137) during testing.

## Step 4 · LeLaN trials

Start one policy server per configuration. Run each block of trials with it.

```bash
mkdir -p ~/vla-socket
ARTIFACTS=$EDGE_ASSETS SOCKET_DIR=~/vla-socket CHECKPOINT_SHA256=$CHECKPOINT_SHA256 PRECISION=fp32 \
    bash code/vla_drive/run_policy_server.sh
```

That is the pretrained configuration. For the fine-tuned one, set `WEIGHTS` to the checkpoint's path relative to `ARTIFACTS`, for example `../demo-runs/run-01/finetune/best.pth`, and `CHECKPOINT_SHA256` to its digest. For the edge-optimized one, add `PRECISION=amp-fp16`.

**Shadow first** (no publisher), with the robot stationary and the object in view:

```bash
OUT=~/vla-trials SOCKET_DIR=~/vla-socket bash code/run_in_stack.sh code/vla_drive/vla_node.py \
    --prompt "go to the bottle in front and stop" --socket /sock/policy.sock --out /out \
    --image-topic /camera/color/image_raw/compressed --trial-id shadow-01 --budget-s 15
```

Read `reasons` in the printed summary. Mostly `clear`, `speed_cap` or `lidar_slow` means the bridge would drive. A run dominated by `lidar_stop`, `turn_sweep_unobserved` or `front_unobserved` means the LiDAR rule would stop the robot every time; see Decision 2 below.

**Drive trial** (attended; add `--drive`, plus `--config-label pretrained|finetuned|finetuned-fp16`):

```bash
OUT=~/vla-trials SOCKET_DIR=~/vla-socket bash code/run_in_stack.sh code/vla_drive/vla_node.py \
    --prompt "go to the bottle in front and stop" --socket /sock/policy.sock --out /out \
    --image-topic /camera/color/image_raw/compressed --trial-id P01-pretrained --config-label pretrained --drive
```

Each trial writes `decisions.jsonl` and `summary.json`. The summary records the outcome (`lidar_stop`, `policy_stopped`, `timeout`, `operator_stop` or `held_too_long:*`), mean and p95 inference latency, and the weights digest. Record the observed result in `testing/evaluation/approach_trials.csv`, then score:

```bash
python3 testing/evaluation/score_approaches.py ~/vla-trials/approach_trials.csv
```

## Decisions the team must make

1. **Success radius vs. stop distance.** The bridge ends a trial when anything in front is within **0.40 m of the LiDAR** (`stop_range_m`). The approach protocol proposes a **0.30 m** success radius. A target the LiDAR can see therefore can never reach 0.30 m. Either measure success from the LiDAR/bumper with a radius of at least 0.45 m, or lower `stop_range_m`. Lowering it is a safety change.
2. **Turn coverage.** LeLaN almost always outputs some turn. The repo's rule, kept here as the default `--turn-check full`, requires a fully observed 360° sweep for any turn. On LM-003367, earlier scans had near returns at 0.03–0.06 m from the robot's own body (EXP_COVERAGE_022). Under the default rule those end every turning trial at once. `--self-filter-m 0.10` drops returns closer than 10 cm, and `--turn-check arc` checks a ±60° front sector for forward curves; pure rotation still needs the full sweep. Both options are **off** by default. Use the shadow-run statistics to decide, and record the decision before any `--drive` trial with them.
3. **Pretrained baseline.** The authors' original LeLaN weights are still missing (Person A). Otherwise, document the Stanford checkpoint as the baseline deviation.
4. **Speed cap.** Decide whether the limo-nav route needs a hard limit before LeLaN trials. Today only the sender limits speed.
5. **Other VLA source.** `limo_vln_adapter` also publishes on `/nav/vla_cmd_vel`. The LeLaN bridge refuses to start while it is active.

## What is still unverified

On 16 December 2026 the read-only `preflight` and `idle` checks passed on LM-003367 with the lab stack running. No test command has been sent to the chassis. Stop time, coast, turn direction, LiDAR stop and odometry scale are unmeasured on hardware; the Step 2 ladder measures them. The camera streamed at about 15 Hz once the stack had settled. The demo recorder has been tested only in host mode, not on the limo-nav network. Inference latency was measured while image builds shared the Jetson, so repeat it under locked conditions for the report.
