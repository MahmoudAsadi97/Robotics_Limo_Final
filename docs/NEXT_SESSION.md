# Continue here

Written on 16 December 2026 for whoever picks this up, a person or a new assistant session. Read [PROJECT_STATUS.md](PROJECT_STATUS.md) first for how the robot works and the whole plan.

## Where things are

| What | Where |
| --- | --- |
| All code and documents | Branch `claude/interesting-shamir-36476e` (not merged into `main` yet) |
| Checkout on the robot's computer | `~/Robotics_Limo_Final/.claude/worktrees/interesting-shamir-36476e`. The folder `~/Robotics_Limo_Final` itself is still on `main` and does not have this work |
| Data too large or not suitable for GitHub, only on the robot | `~/sim-work`: 48 demonstrations (`demos`), fine-tuned weights (`run-01/finetune/best.pth`, SHA-256 `4a152114…`), study (`study-01`) |
| LeLaN weights and sources, only on the robot | `~/limo-edge-artifacts.vaDkd2GH` |
| Simulation image, only on the robot | `limo-nav-sim:harmonic`, built by `simulation/docker/Dockerfile` |

## What to do next

1. **Finish the simulated comparison** (69 trials, about 1 hour) **and its control** (64 runs, about 1 hour). The lab stack must be off. Finished trials are skipped.

   ```bash
   cd ~/Robotics_Limo_Final/.claude/worktrees/interesting-shamir-36476e && bash simulation/supervise.sh ~/sim-work/study-01 run && bash simulation/supervise.sh ~/sim-work/study-01 control
   ```

2. **Score it**, put the result in section 4 of `PROJECT_STATUS.md`, and delete `simulation/results/study-01-partial`.

   ```bash
   cd ~/Robotics_Limo_Final/.claude/worktrees/interesting-shamir-36476e && python3 simulation/summarize_study.py ~/sim-work/study-01 simulation/results/study-01
   ```

3. Stop the simulation with `bash simulation/run_sim.sh down`, then go on with the steps at the real robot in `PROJECT_STATUS.md`, section 5.

## Rules that matter

- **Do not edit these files until step 1 is finished.** The study checks their digests and refuses to continue if they changed: `code/vla_drive/policy_server.py`, `governor.py` and `vla_node.py`, `code/edge_benchmark/lelan_baseline.py`, `PROJECT_RECOVERY/config/safety.example.json`, `simulation/sim_trials.py`, `simulation/models/limo_pro/model.sdf`, `simulation/worlds/approach_arena.sdf`.
- **Never drive the real robot without a person beside it** holding the hardware stop.
- **Memory:** the simulator with LeLaN and the full lab stack do not fit together. The computer rebooted once under that load. Training and the simulator should not run together either.
- **The lab stack was left off.** Start it only to use the robot: `cd ~/limo_nav/source/limo_docker && docker compose up -d`.
- Do not change the rules, scenes or scoring after seeing results. Report a fine-tuned model that does not drive better as exactly that.

## Known gaps

- The named object is the nearest one in 24 of 32 scenes. Only the control shows whether the model follows the words.
- The fine-tuned model was trained on 16 simulated scenes and has only a few layers retrained (the action head).
- The simulation has no depth camera and no wheel slip.
- In this setup AMP-FP16 was not faster than FP32 in the pilot runs. Check this in the finished study before calling it an optimization.
