# LM-003520 footprint filter in the mapping path

15 December 2026 in the private Mahmoud_Dev checkout. The operator requested applying the rectangular self-filter and assessing rear coverage with the current hardware. No publication or driving. Use the existing six-sweep repeatability check, unpadded nominal body and inner margin. Mask selected returns on an independent SLAM topic only. The raw scan, depth and motion checks remain independent. Missing beams cannot count as clearing rays.

Check against archived LM-003520 scans, including the latest three fixed and variable grid captures. Inspect the integrated launch without running the drive stack. Under standing permission for stationary checks only, use the bounded route-check on an idle unit. It checks the serial identities, supplies real sensors and read-only wheel feedback to an unprivileged private planner without serial devices, and requests paths only. No controller, drive goal, velocity command or motion authorization. Stop on ownership or telemetry faults and verify release.

## Results and limitations

The local checkout was based on 89f9dfd with uncommitted changes. LM-003520 uses the registered camera and nominal laser offset of 103 mm forward. The nominal rectangle is 322 by 220 mm. The independent raw scan continues to reach collision monitoring, obstacle layers and the physical supervisor. RoomMap supplies /mapping/body_scan to SLAM. A candidate must lie over 120 degrees from forward, fall below 160 mm, lie more than 20 mm inside the rectangle and recur within 20 mm in three of six distinct scans. It becomes NaN in that copy. Neither the removal nor any missing beam provides evidence of free space. Retain the raw SLAM grid and add unknown borders for the costmap. Low objects need matched floor evidence to remove their votes. The project still requires the separate raw travel, turn and commissioning checks.

Two read-only attempts in Asia/Shanghai on 15 December 2026 used ./limo.sh route-check. Both ended before a complete stationary plan. In the 20:14:23 log a mapping sample omitted 36 returns and the independent checker rejected a changed endpoint. The archived data reproduced a boundary disagreement between float32 and double at 160 mm. The filter now preserves that boundary. The original failing sweep was not independently recovered, so that explanation remains provisional. After a separate set of robot containers appeared and went away, the second attempt at 20:16:19 stopped on unexpected chassis feedback. System packet 0x211 indicated control mode 1 where this check expects idle mode 0. Wheel feedback showed no motion. The cause of the mode change is unknown. Both aborts reported a planner child shutdown timeout and successful device release. Follow-up code reports the control mode and reaps a stuck activation process. These shutdown changes still need a clean hardware run. No other session was stopped.

[Results](result.txt) use only the three saved physical scans from [experiment 062](../EXP_SCAN_GRID_062/procedure.md) and the pinned isolated Jazzy guest. Excluding five warmup sweeps per recording left 290 output scans from 305 settled inputs. The filter omitted 10,760 likely internal returns and preserved all 67,220 valid measurements outside the nominal body. The independent checker accepted every output and the original arrays were unchanged. Across all 305 raw sweeps, the straight-only check reported a front gap first on 201 sweeps and a side gap on the other 104. A gap does not prove an obstacle. These numbers measure coverage. The rear blind sector cannot be reconstructed by filtering.

The launch check constructed the LM-003520 and default configurations without starting a graph. Both obstacle layers on LM-003520 keep raw scan marking and the depth input. The global planner rejects unknown travel. The physical supervisor checks the sensor subscribers before mission dispatch. The final configuration still needs live verification. Integration tests for session, export, clearance, robot profile and hallway ran 32 cases, including two skips. No driver started, no motion command was sent and no code was published.

## Recheck and next action

From the private checkout, verify the recorded data and launch descriptions without any robot devices.

```bash
d=PROJECT_RECOVERY/experiments/EXP_BODY_MAP_063
sha256sum --quiet -c "$d/evidence.sha256"
bash "$d/verify.sh" | diff -u "$d/result.txt" -
```

All hardware profiles and installed overlays stayed unchanged. When the unit is exclusively available in idle mode, repeat the stationary route check. Review the mapping route, raw measurements, paired plans, release result and any tracebacks. The next design to evaluate with current hardware is a forward approach with synchronized, calibrated depth evidence for gaps and full coverage of the area swept by the body. A blocked return needs an operator handoff. Rear sensing, verified stopping on command loss, calibration and live motion testing remain open.
