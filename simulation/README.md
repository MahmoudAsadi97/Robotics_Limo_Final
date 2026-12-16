# Simulated LM-003367

A Gazebo Harmonic model of the robot that runs the lab's own safety layer and this project's own tools. It exists to develop and compare LeLaN without commanding the real chassis. **Everything produced here is a simulation result, not a physical trial.**

| Same as the robot | Different from the robot |
| --- | --- |
| Topic names, frames, discovery-server network layout | Own Docker network (`limo_sim_ros`, no route out), ROS domain 97, host name `limo-sim` |
| `limo_safety` (mux, watchdog, collision monitor) from the lab image, unmodified | No depth camera, so the low-obstacle stop zone gets no data |
| Size, LiDAR position, 247 beams over ±110°, camera position and focal length ([measured](../docs/ROBOT_INVENTORY.md)) | Two driven wheels and skids instead of four-wheel skid-steer: no wheel slip |
| LeLaN server, governor, demo recorder and training pipeline | Rendered images, even lighting, four object models, perfect calibration |

## Run it

Needs the lab image `limo_robot:latest`, the NVIDIA container runtime and about 2.8 GB of free memory. Build once, then start:

```bash
docker build -t limo-nav-sim:harmonic simulation/docker
```

```bash
bash simulation/run_sim.sh up
```

| Step | Command |
| --- | --- |
| Motion acceptance ladder | `REPORTS=~/sim-work/ladder bash simulation/run_ladder.sh` |
| Collision detector self-test | `source simulation/sim_env.sh && OUT=~/sim-work/contact bash code/run_in_stack.sh simulation/check_contact.py` |
| Scenes | `python3 simulation/scenarios.py demos --seed 100 > ~/sim-work/demos.json` |
| 48 demonstrations | `python3 simulation/collect_demos.py ~/sim-work/demos.json ~/sim-work/demos` |
| Fine-tune (stop the simulation first) | `PROVENANCE=simulation EPOCHS=40 INDEX=~/sim-work/demos/index.csv RUN=~/sim-work/run-01 bash code/demonstrations/run_pipeline.sh all` with `EDGE_ASSETS` and `MCAP_DEPS` set |
| Freeze the comparison | `python3 simulation/run_trials.py plan ~/sim-work/trials.json --finetuned ~/sim-work/run-01/finetune/best.pth --study ~/sim-work/study-01` |
| Run it, resuming after interruptions | `bash simulation/supervise.sh ~/sim-work/study-01 run`, then the same with `control` |
| Score it | `python3 simulation/summarize_study.py ~/sim-work/study-01 simulation/results/study-01` |
| Stop | `bash simulation/run_sim.sh down` |

`mem_guard.sh` runs beside the simulation and stops only the simulation and the policy server when memory runs low.

The furniture models are from AWS RoboMaker's residential set ([licence](models/LICENSE.aws-robomaker-residential)).
