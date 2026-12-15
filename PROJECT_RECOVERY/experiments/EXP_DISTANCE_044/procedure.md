# Four-metre driver rehearsal · 14 December 2026

Mahmoud requested a four-metre trial. Codex extended the [isolated driver check](../EXP_CHASSIS_042/procedure.md) for Person B from 388d21b on limo003520 under the standing stationary authorization. The private domain 96 container has no host network or chassis devices. The driver's commanded mode log refers to the pseudo-terminal. The separate [read-only domain 93 query](graph.json) checks actual graph availability. No live motion or chassis startup occurred.

From the tested checkout on this unit, use the [038 overlay](../EXP_MAPPING_038/procedure.md).

```bash
bash testing/integration/chassis_check.sh "$HOME/limo-map-params.JROG26XV" four-metres
bash testing/integration/chassis_check.sh "$HOME/limo-map-params.JROG26XV"
LIMO_COURSE_DOMAIN=93 bash testing/integration/final_test.sh check --instruction 'find the black box'
```

The [fixture](../../../testing/integration/chassis_check.py) feeds the last virtual driver packet back as synthetic velocity. It checks endpoint names, packet freshness, forward-only speed up to 0.10 m/s, driver odometry and the final zero packet and feedback. A 44 s deadline bounds the simulated advance. This ideal loop cannot measure actual distance, stopping response or wheel slip. The 3 m physical mission radius and unit restrictions are unchanged. Physical work still requires unit commissioning and separate [trial supervision](../../SAFETY_PROTOCOL.md).

[Rehearsal results](results.txt) show 4.002 m in 40.06 s, 1008 odometry messages and final zero feedback. The original short check also passed. Live readiness returned 2 with 13 conditions unmet.
