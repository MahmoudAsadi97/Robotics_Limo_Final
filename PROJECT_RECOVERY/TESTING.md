# Verification

The sensor deadline correction passed the full suite on 11 December, with 92 passes and zero skips. The corrected acquisition also ran against three generated DDS streams on the Jetson. [Suite transcript](test_logs/20261211-sensor-deadline-offline.txt) · [Acquisition results](experiments/EXP_SENSOR_FIXTURE_003/procedure.md)

On 11 December 2026 during the evening follow-up, all **91 offline tests passed**, with zero skips across seven suites. Independent syntax checks passed for 62 Python sources and seven shell scripts. [Offline regression log](test_logs/20261211-away-offline-tests.txt)

From the checkout run `bash PROJECT_RECOVERY/scripts/run_offline_tests.sh`. With system Python on the audited Jetson supply `PYTHONPATH=/home/student/.local/share/limo-nav-offline-20261211/packages` to enable the MCAP tests. For another robot see SETUP_GUIDE.md. Keep test stdout/stderr and inspect skipped counts; an unavailable optional dependency can skip real CDR integration. Pure tests use generated messages/files and temporary folders. The dataset, edge and replay tests start no physical ROS stack. [Complete output](test_logs/20261211-final-offline-tests.txt)

| Verification | What it establishes |
|---|---|
| Edge estimator, telemetry, LightNav adapter fixtures and block comparison | Aggregation, scope matching, quantiles, input handling and precision comparison logic. Actual neural inference requires the separate recorded GPU runs. |
| Environment/graph/health suite | Distinguishes driver availability, permission errors, stream timing/invalid data and graph presence. Current physical sampling remained canceled. |
| ROS 2 CDR MCAP conversion and scoring | Generated binary messages flow through the normal importer. Grouping, duplicate bags/frames, short horizons, exact instruction, training-record validation and missing data are exercised. |
| Data collection planner | Generates a proposed recording command with distinct typed required roles. No recorder or publisher is run. |
| Replay safety | Eight prerecorded frames and synthetic clear/fault scenarios; stale/invalid input and latched stop checks. |
| Actual model tests | GPU public prompt-swap predictions, repeat blocks, historical RGB replay, ONNX export/engine build, full hybrid inference; CPU fixture training plus checkpoint reload. |
| Recovery | Source backup hashes/verification, local docs link checks, branch/base, source-only inventory and original master digests. |

Use `python3 PROJECT_RECOVERY/scripts/prepare_experiment.py NEW_ID --phase N --kind offline --objective ...` with an ID starting EXP_ to reserve a fresh folder and capture revision and status. Restore [saved artifacts](ARTIFACT_MANIFEST.md) and direct all rerun outputs to fresh paths. Recompute the two matched performance tables with compare_lelan_blocks.py using each experiment's blocks directory. `python3 PROJECT_RECOVERY/analysis/plot_edge.py /tmp/new-plot.png` regenerates the latency chart.

The operator permits autonomous chassis-stationary sensor and compute work on isolated paths. A drive-capable startup or wheel command requires a bounded procedure, on-site supervision and the unit-specific stop checks. The regression suite operates offline. [Physical testing procedure](SAFETY_PROTOCOL.md) · [Operator amendment](TEST_APPROVALS.md)

**Phase 2, 11 December.** The 104-test offline suite includes 12 cases for scan-validity interlock timing, malformed scans, angular coverage, fault latching and deliberate rearm. [Suite transcript](test_logs/20261211-phase2-interlock-offline.txt) · [Installed monitor replay](experiments/EXP_STOP_DDS_011/procedure.md) · [Private interlock integration](experiments/EXP_STOP_INTERLOCK_012/procedure.md)

**Stationary camera, LiDAR and policy integration.** Run the [014 checks](experiments/EXP_SHADOW_014/reproduce.md) to verify frame hashes, the scan rows actually available at decision time, component exits, timing and STOP. The [015 experiment](experiments/EXP_REARM_015/procedure.md) tests post-rearm intent with the installed Nav2 monitor. The [016 comparison](experiments/EXP_RGB_STREAM_016/procedure.md) measures camera streaming in isolation. The [017 replay](experiments/EXP_SOURCE_017/procedure.md) verifies that an inference result preserves its source observation time. [109 repository regression tests](test_logs/20261211-stationary-integration-offline.txt) · [014 timing and selector tests](test_logs/20261211-shadow014-tests.txt)

**SSH handover publication.** The full offline suite passed 113 tests with private MCAP dependencies available. Four publication regressions checked the staged contents and outgoing history. The guard checks the expected branch and remote, known private source names, supported file signatures and the identities of reviewed generated figures. Run the evidence replays separately to compare stored physical measurements. [Complete test transcript](test_logs/20261211-publication-tests.txt) · [Fresh-checkout commands and publication procedure](HANDOVER_NEW_SSH.md)
