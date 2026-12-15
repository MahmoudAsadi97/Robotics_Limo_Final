# Commands by purpose

Run from the root of the authorized, verified checkout. Use the existing Python 3.8+ interpreter or a private package path. Each row identifies whether it uses files, reads system metadata or requires robot resources. Current startup, replay and asset-restore commands are in the [new SSH handover](HANDOVER_NEW_SSH.md).

| Purpose | Entry point | Inputs, behavior and boundary |
|---|---|---|
| Git guard | `pwd -P; git rev-parse --show-toplevel; git branch --show-current; git remote -v; git status --short --branch; git worktree list` | Read-only. Also check owner, concurrent processes and original changes. |
| Check supplied material | `python3 PROJECT_RECOVERY/scripts/inspect_references.py "$REFERENCE_SOURCE"` | Local archives and PDFs; see inventory for controlled extraction and checksum verification. |
| Inspect host | `bash PROJECT_RECOVERY/scripts/inspect_environment.sh NEW_DIRECTORY` | Use a fresh destination. Inventory packages, devices and Docker metadata. |
| ROS discovery | `python3 PROJECT_RECOVERY/scripts/verify_robot_interfaces.py --help` | Use existing sourced ROS runtime and exact, process-local domain. Metadata only; domain reach matters. |
| Unit/integration tests | `bash PROJECT_RECOVERY/scripts/run_offline_tests.sh` | Synthetic or archived file fixtures only. Does not launch hardware nodes. Set PYTHON_BIN/PYTHONPATH for MCAP dependencies. |
| Measure policy | `code/edge_benchmark/run_lelan_edge.sh` | See model manifest for the four arguments and read-only mounts. Measures on saved RGB/text only. |
| Replay detector | `python3 testing/evaluation/replay_stationary.py MODEL SCENES` | CPU-only ONNX inference on saved frames. |
| Replay safety | `python3 testing/replay/score_replay.py --help` | Reads saved actions/scans. Output is an offline decision. |
| Prepare and train | `python3 code/demonstrations/prepare.py --help`, `finetune.py --help`, `evaluate_actions.py --help` | Local files and trajectory splits. Use the dataset guide; trained checkpoints are external artifacts. |
| Score physical trial sheets | `python3 testing/evaluation/score_approaches.py SHEET.csv` | File-only annotation analysis; leave missing data blank. |
| Source snapshot | `python3 PROJECT_RECOVERY/scripts/backup.py create NEW_PATH.tar.gz` | Private archive outside Git, no transfer; verify with `verify` operation. |
| Stationary sampling | `PROJECT_RECOVERY/scripts/sensor_health.py` | Offline statistics mode runs on fixtures. Bounded live capture under the standing stationary authorization requires verified sensor-only isolation and fresh pre/post checks. A drive-capable path needs specific approval and supervision. |

Do not run an archived start.sh, robot launch, ros2 bag play, ROS instruction publisher or velocity publisher in any offline test. The installed limo-jazzy wrapper can remove a named container and start a base component. Read code and propose an exact supervised procedure before any operational use.
