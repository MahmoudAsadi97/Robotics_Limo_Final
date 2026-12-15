> Archived lab document from the source project. All publication instructions and approvals apply only to the original environment.

# LIMO-NAV edge benchmarking and evaluation

**14 December 2026 · [EXP_NAV_049](../PROJECT_RECOVERY/experiments/EXP_NAV_049/procedure.md).** Stationary mapping and isolated Nav2 search are available through limo.sh. Physical autonomous exploration remains blocked.

**14 December 2026 · [EXP_COMPOSE_048](../PROJECT_RECOVERY/experiments/EXP_COMPOSE_048/procedure.md).** Run `./limo.sh start --target "black box" --seconds 300` on the prepared Jetson for stationary live perception. Use `./limo.sh logs` for one combined error log.

**Search in an unfamiliar room · 14 December 2026.** Run `bash testing/integration/hallway.sh --search-demo --seconds 600` from this branch on the Jetson. Forward port 8767 and open http://127.0.0.1:8767/. Choose an environment, set **Out of sight**, enter **find a red backpack** and click **Run simulation**. Watch the map grow as the robot searches and returns. [Online mapping, trials and physical limits](../PROJECT_RECOVERY/experiments/EXP_MAPPING_038/procedure.md)

**Mahmoud Asadi Heris (@MahmoudAsadiH)** is the project contributor responsible for edge AI deployment, inference benchmarking and trial evaluation (Person B). Mahmoud set up the classroom scene, measured the obstacle distances and supervised the stationary robot work. The contribution record identifies team responsibilities, upstream models and Codex-assisted implementation. [Contributor profile](https://github.com/MahmoudAsadiH) · [Contribution record](../PROJECT_RECOVERY/TEAM_CONTRIBUTIONS.md)

**Final integration rehearsal.** Run the language-to-navigation demonstration with a saved image and a synthetic room on the Jetson. [Five-stage guide and acceptance tests](../PROJECT_RECOVERY/FINAL_INTEGRATION.md)

**New SSH or Codex session?** Start with [Mahmoud’s end-of-day handover](../PROJECT_RECOVERY/HANDOVER_NEW_SSH.md). It covers the objectives, the three project phases, the experiments from the original assignment through the final robot session, and the first tasks to pick up. For slides and measured comparisons, use the [presentation guide](../PROJECT_RECOVERY/PRESENTATION_EVIDENCE.md). For approvals and the chronology, use the [session record](../PROJECT_RECOVERY/SESSION_RECORD_2026-12-11.md).

**Physical status on 11 December.** Live LeLaN inference, registered camera/depth, LiDAR, black-box inference and the dashboard worked on `limo003367`. The real mission stopped at readiness before running the search, approach or return. The latest experiment explains why the visible box was rejected and where the scanner measured close returns. [Detector evidence](../PROJECT_RECOVERY/experiments/EXP_DIAG_030/detector.md) · [LiDAR evidence](../PROJECT_RECOVERY/experiments/EXP_DIAG_030/procedure.md) · [Course runbook](../PROJECT_RECOVERY/experiments/EXP_FINAL_029/procedure.md)

Person B's work on `Mahmoud_Dev` covers inference performance, device setup and trial scoring. From the repository root, these two commands run offline with Python 3.8+:

```sh
python3 code/edge_benchmark/bench.py --kind smoke --config cpu-smoke --output /tmp/limo-bench.csv
python3 testing/evaluation/compute_metrics.py testing/evaluation/examples/run_sheet.csv testing/evaluation/examples/events.csv
```

The first command writes a timing row for a fixed CPU workload. The second scores three synthetic missions, including target absence and a pause during guiding.

| Task | Start here |
| --- | --- |
| Benchmark local weights and compare configurations | [Runner and CSV definitions](../code/edge_benchmark/README.md) · [Model commands and reference YOLO measurements](../code/edge_benchmark/MODELS.md) |
| Capture the Jetson's installed software, memory and power mode | [Device checklist](../code/edge_deploy/README.md) |
| Score recorded trials, including timing and safety interventions | [Evaluation protocol](../testing/evaluation/PROTOCOL.md) · [ROS 2 MCAP import](../testing/evaluation/MCAP.md) |
| Score the proposal’s visible-object approach trials | [Approach scoring and paired comparisons](../testing/evaluation/APPROACH.md) · [Edge decision record](../docs/edge_decisions.md) |

For the active robot audit, reproducible LeLaN measurements, test approvals and continuation instructions, start with the [recovery index](../PROJECT_RECOVERY/README.md) and [operating agreement](../AGENTS.md).

The [final physical test runbook](../PROJECT_RECOVERY/experiments/EXP_FINAL_029/procedure.md) covers the supervised −180°/+180° sweep, nearest-box stand-off and return to the recorded home pose. Run `bash testing/integration/final_test.sh check` on the robot for current readiness.
