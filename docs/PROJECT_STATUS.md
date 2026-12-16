# LIMO-NAV: how it works, what is done, what is next

Status on 16 December 2026. This page is the starting point. Details are linked. To continue the work, see [NEXT_SESSION.md](NEXT_SESSION.md).

**In one paragraph.** A person types an instruction such as "go to the chair". A vision-language-action model (LeLaN) on the robot's Jetson looks at the camera image and the sentence and outputs a speed and a turn rate, ten times per second. Independent LiDAR safety software decides whether the robot may carry them out. The complete chain has been built and works in simulation. On the real robot only stationary, read-only checks have been made. **The real robot has not yet been driven by this software.**

## 1. How the robot works

```mermaid
flowchart LR
    I["Instruction: go to the chair"] --> P
    C["Camera image, 10 Hz"] --> P["LeLaN on the Jetson GPU"]
    P -->|"speed, turn rate"| G["Governor: max 0.10 m/s and 0.30 rad/s, no reverse, LiDAR stop at 0.40 m"]
    L["LiDAR scan, 10 Hz"] --> G
    G -->|/nav/vla_cmd_vel| M["twist_mux: gamepad beats LeLaN, e-stop blocks all"]
    M --> W["Watchdog: zero after 0.5 s of silence"]
    W --> K["Collision monitor: slows to 40 %, stops 0.20 m from the bumper"]
    L --> K
    K -->|/cmd_vel| B["limo_base: motors"]
```

1. **See and understand.** `policy_server.py` runs LeLaN in a GPU container with no network. It receives one JPEG and the sentence and returns 24 future speed and turn pairs. Only the first pair is used, then it looks again.
2. **Check.** `vla_node.py` and `governor.py` refuse stale images or scans, cap the speed, forbid reverse, and end the run when something in front is within 0.40 m of the LiDAR. That is also how a successful approach normally ends.
3. **Arbitrate.** The lab stack's `twist_mux` gives a person's gamepad priority over LeLaN.
4. **Protect.** The lab stack's collision monitor checks every command again, whoever sent it.
5. **Move.** `limo_base` turns `/cmd_vel` into wheel motion and reports odometry.

LeLaN never reaches the motors directly. If the model, the camera, the LiDAR or the network fails, commands stop and the wheels stop by themselves.

The repository also holds a second, earlier approach: search with object detection, mapping and Nav2, then return to the start ([README](../README.md#how-a-mission-works)). It is an extension; the proposal's goal is the LeLaN approach above.

### The robot

| | LM-003367 |
| --- | --- |
| Base | AgileX LIMO Pro, 0.322 × 0.220 m, four wheels, steered by wheel-speed difference in this project |
| Computer | NVIDIA Jetson Orin Nano, 6 cores, 7.5 GB shared by CPU and GPU, Ubuntu 20.04 |
| Sensors | Orbbec Dabai colour and depth camera, YDLIDAR T-mini Pro (220° used, about 10 Hz), wheel odometry, IMU |
| Robot software | Lab Docker stack in ROS 2 Jazzy: drivers, safety layer, mapping, Nav2, web page |
| Model software | LeLaN in PyTorch 2.2 in a separate GPU container |

Every measured value, topic, frame and container is in the [robot inventory](ROBOT_INVENTORY.md). Earlier records cover [configuration](../PROJECT_RECOVERY/ROBOT_CONFIGURATION.md) and [architecture](../PROJECT_RECOVERY/ARCHITECTURE.md).

## 2. The original plan and where it stands

The proposal ([specification](../PROJECT_RECOVERY/PROJECT_SPEC.md)) asks for a LIMO Pro that approaches a visible object named in text, using a fine-tuned vision-language-action model that runs on the robot, with independent LiDAR safety.

| Planned | Simulation | Real robot |
| --- | --- | --- |
| Text and camera image → navigation action, on the Jetson | Done | Inference done on live images; never used to drive |
| Independent LiDAR safety layer | Done: stops and holds | Installed; stopping not yet tested |
| 30–60 synchronized teleoperated demonstrations | 48, by a scripted driver | **0: to do** |
| Split by whole trajectories, fine-tune LeLaN | Done | **To do** |
| FP16 optimization | Done | Done and timed on recorded images |
| Further quantization (INT8) | Not done | **To investigate**, optional if FP16 is enough |
| Repeated matched trials of pretrained, fine-tuned and optimized | Paused, 27 of 96 done | **To do** |
| Metrics 1–4: target selection, navigation success, collision rate, intervention rate | When the trials are finished | **To do** |
| Metrics 5–9: mean and p95 latency, rate, model size, GPU memory | When the trials are finished | [Measured on the Jetson for the pretrained model](../PROJECT_RECOVERY/RESULTS.md); repeat for the model trained on real data |
| Live demonstration and presentation | – | **To do** |

Optional in the plan and not required for the goal: search for hidden objects, mapping and return to start. Their software exists and was rehearsed with generated inputs; it was never run as a physical mission. Earlier plans are kept in the [roadmap](../PROJECT_RECOVERY/ROADMAP.md), the [requirement tracking](../PROJECT_RECOVERY/REQUIREMENTS_TRACEABILITY.md) and the [integration plan](../PROJECT_RECOVERY/FINAL_INTEGRATION.md).

## 3. What has been done

| Part | State | Evidence |
| --- | --- | --- |
| Robot hardware and software inventory | Done, read-only | [Inventory](ROBOT_INVENTORY.md) |
| Tools reach the robot's private ROS network | Done | `code/run_in_stack.sh`, `code/stack_net.sh` |
| Motion acceptance tests (does it move as expected?) | Written; pass in simulation | [`code/motion_check`](../code/motion_check/) |
| Live LeLaN bridge with safety governor | Written; drives in simulation | [`code/vla_drive`](../code/vla_drive/) |
| Demonstration recorder and training pipeline | Written; used for 48 simulated demonstrations | [`code/demonstrations`](../code/demonstrations/) |
| Gazebo model of LM-003367 with the lab's safety layer | Done | [`simulation`](../simulation/README.md) |
| Fine-tuning LeLaN | Done on simulated demonstrations | [Results](../simulation/results/finetune/) |
| Pretrained / fine-tuned / FP16 comparison | Paused: 27 of 96 planned trials done | [Method](../simulation/README.md) |

## 4. What has been achieved

**On the real robot (stationary):** preflight and idle checks passed, all sensors stream, and the command route is as expected. A LiDAR driver setting that had turned the scan by 180° was noticed, so that the safety zones looked backwards; the team's driver fix is confirmed in the live scan.

**In simulation:**

- **Motion:** all seven acceptance checks pass. The robot goes forward 0.10 m, turns the right way, stops by itself when commands stop, does not start against an obstacle 0.20 m away, and halts before touching one. [Reports](../simulation/results/motion_checks/)
- **Data:** 48 scripted demonstrations, 16 scenes with 3 starts each, 4 objects, two distractors per scene, no collision.
- **Learning:** error against held-out demonstrations (6 runs in 2 unseen scenes; lower is better):

| Model | Speed error, next action | Turn error, next action | Speed error, 8 s ahead | Turn error, 8 s ahead |
| --- | --- | --- | --- | --- |
| Pretrained LeLaN | 0.042 m/s | 0.066 rad/s | 0.071 m/s | 0.044 rad/s |
| Fine-tuned | **0.017 m/s** | **0.019 rad/s** | **0.018 m/s** | **0.006 rad/s** |

Imitating demonstrations better does not prove better navigation. That is what the closed-loop comparison measures.

<!-- study -->
**Closed-loop comparison (paused, 27 of 96 trials done).** 32 new scenes are to be driven by each of the three models, followed by a control in which the same scenes name a different object. The control is needed because the named object is also the nearest one in 24 of the 32 scenes, so a model that ignores the words could still score well. No result is quoted until all trials are finished. To continue from where it stopped: `bash simulation/supervise.sh ~/sim-work/study-01 run`, then the same with `control`.
<!-- /study -->

## 5. Next steps to make it fully work

Finish the simulated comparison and its control first; that needs no robot. Steps 1, 2, 4 and 6 need a person beside the real robot with the hardware stop in hand. Commands are in the [final runbook](FINAL_RUNBOOK.md).

| # | Step | Done when |
| --- | --- | --- |
| 1 | **Start the lab stack and check the LiDAR direction.** Hold a box 0.5 m in front and run `preflight` | `front_m` drops to about 0.5 and it prints `PREFLIGHT OK` |
| 2 | **Motion ladder**, first with the wheels off the ground, then on the floor | All seven checks pass on LM-003367 |
| 3 | **Decide the open settings** (below) and write them down | Every decision is recorded before LeLaN drives |
| 4 | **Record 30 to 60 real demonstrations** with the gamepad, at least 7 different object layouts | `index.csv` lists them, with no incomplete recording |
| 5 | **Fine-tune on the real demonstrations** with the same pipeline | Held-out error is below the pretrained model's |
| 6 | **Shadow run, then supervised trials**: the same 30 setups with each of the three models | Selection, success, collision and intervention rates are scored |
| 7 | **Report** the physical results beside the simulated ones | Proposal metrics are filled in |

**Decisions for the team**

- **Arrival distance.** The robot stops 0.40 m from what the LiDAR sees, so the proposed 0.30 m success radius can never be met. The simulation uses 0.50 m from the LiDAR.
- **Turning rule.** The LiDAR sees 220°, so the strict rule "any turn needs a full 360° view" would block every LeLaN drive. The simulation uses `--turn-check arc`, which checks a wider front sector.
- **Speed limit.** The lab stack has none of its own. Only the sender limits speed.
- **Memory.** LeLaN, the full lab stack and anything else large do not fit together. Stop the perception jobs that a trial does not need ([measurements](ROBOT_INVENTORY.md#memory-what-fits-on-the-computer)).
- **Baseline.** The "pretrained" weights (SHA-256 `654fa4f4…`) are a LeLaN checkpoint that Stanford had already fine-tuned in simulation, not the LeLaN authors' original file. Obtain the original or state this in the report.

**What simulation cannot tell us:** real lighting and clutter, wheel slip, braking distance, camera blur and the depth-based low-obstacle zone. The fine-tuned weights learned rendered images, so they should be a starting point for step 5, not the final model.
