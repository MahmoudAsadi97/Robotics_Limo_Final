# EXP_SCAN_007 · Reproduction and evidence

The [frozen proposal](proposal.md) specifies the isolated environment, 30-second ceiling and acceptance criteria. The negative control used `bash PROJECT_RECOVERY/experiments/EXP_SCAN_007/run.sh fixture` in the private checkout. The driver tried the configured 115200 baud with no hardware mapped and exited with the expected missing-port diagnostic. The [verification record](fixture/verification.json) pins the observer, isolation guard, host precheck, launcher and scan-health implementation. Capture stdout and stderr separately when repeating an offline control.

The [approved one-shot result](live-20261211T111418Z-s_mrv93v/outcome.md) includes the host identity, immutable image ID, exact config, ROS graph, driver output, exit status and postcheck. The full offline suite also passed all 92 tests. [Suite transcript](../../test_logs/20261211-scan007-offline.txt)
