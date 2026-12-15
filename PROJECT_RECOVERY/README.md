# LIMO-NAV recovery

**14 December 2026 · [EXP_MAPPING_038](experiments/EXP_MAPPING_038/procedure.md).** Try the online mapping demo in three layouts. The physical search requires a fresh mapping session in each new environment.

**14 December 2026 · [EXP_SEARCH_034](experiments/EXP_SEARCH_034/procedure.md).** Start with the simulated search dashboard. The operator’s extended mission saves home, seeks a named object, approaches and returns.

**14 December · Operator-run [hallway monitor](experiments/EXP_HALLWAY_032/procedure.md).** Start here for stationary object queries, sensor plots, the synthetic preview and read-only navigation telemetry.

**Start here on a new login.** Follow the [SSH handover](HANDOVER_NEW_SSH.md). It distinguishes a second login to the same Jetson from recovery on a different machine. The [11 December session record](SESSION_RECORD_2026-12-11.md) ties the operator's decisions to the code, experiments, failed attempts and remaining work. The [presentation evidence guide](PRESENTATION_EVIDENCE.md) relates those results to the official project description.

**Latest physical diagnostics.** A scan-only observation localized the turn veto to short rear and right returns. Five matched RGB-D frames reproduced the darkness rejection on a visible box. The accepted-candidate list was empty and the floor mission stayed gated. [Sector analysis](experiments/EXP_DIAG_030/procedure.md) · [Detector analysis](experiments/EXP_DIAG_030/detector.md)

**Stationary LeLaN result from experiment 021.** On `limo003367`, a single hardware stream provided eight sets of 24 predicted velocity pairs using a real Stanford Mobiπ LeLaN checkpoint. At the eight decision instants, frame age was 73.41–136.39 ms against a 250 ms budget. The maximum absolute camera–scan skew was 49.85 ms against a 50 ms budget. All decisions were STOP. The next physical milestone is a supervised, contained test of this chassis's independent stop and behavior after loss of commands. [Commissioning report](phase_reports/stationary_commissioning.md) · [Live stream](experiments/EXP_STREAM_021/procedure.md) · [Chassis readiness](analysis/chassis_stop_readiness.md)

| Need | Source |
|---|---|
| User authority and academic scope | [Operating agreement](../AGENTS.md) · [Full specification](PROJECT_OPERATING_SPEC.md) · [Academic requirements](PROJECT_SPEC.md) · [Traceability](REQUIREMENTS_TRACEABILITY.md) |
| State and ownership | [Roadmap](ROADMAP.md) · [Progress](PROGRESS.md) · [Contributions](TEAM_CONTRIBUTIONS.md) · [Changes](CHANGELOG.md) |
| Restore a working checkout | [Setup](SETUP_GUIDE.md) · [Dependencies](DEPENDENCIES.md) · [Artifacts](ARTIFACT_MANIFEST.md) · [Reference inventory](REFERENCE_INVENTORY.md) · [Commands](COMMANDS.md) |
| Understand the robot and software | [Architecture](ARCHITECTURE.md) · [Robot configuration](ROBOT_CONFIGURATION.md) · [Environment audit](ENVIRONMENT_AUDIT.md) · [Compatibility](ENVIRONMENT_COMPATIBILITY.md) |
| Reproduce scientific results | [Benchmark measurements](benchmark_results/README.md) · [Plot](analysis/edge_latency.png) · [Experiment index](EXPERIMENT_INDEX.md) · [Scientific protocol](EXPERIMENT_PROTOCOL.md) · [Tests](TESTING.md) |
| Recover model and data workflow | [Model manifest](model_manifests/lelan.md) · [Dataset contract](dataset_manifests/README.md) · [Recording handoff](dataset_manifests/recording.md) |
| Continue safely | [Safety procedure](SAFETY_PROTOCOL.md) · [Approval register](TEST_APPROVALS.md) · [Troubleshooting](TROUBLESHOOTING.md) |
| Defend the engineering decisions | [Technical decisions](DECISIONS.md) · [Evidence-based changes](IMPROVEMENT_HISTORY.md) · [Research](REFERENCES.md) · [Phase reports](phase_reports/) |

The input archives, raw private assets, model binaries, engines and synthetic rehearsal checkpoint remain outside Git. Their manifests identify storage, hashes, versions and recovery paths. The user approved saving the reviewed code and compact evidence to origin/Mahmoud_Dev. The five original supplied files must stay local.
