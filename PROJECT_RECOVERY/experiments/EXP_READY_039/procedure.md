# Physical search readiness after online mapping · 14 December 2026

Mahmoud requested the physical run command. Codex checked limo003520 at d90e1c0 on Mahmoud_Dev for Person B under the [standing read-only authorization](../../TEST_APPROVALS.md). The operator had the separate simulation dashboard running. No other Docker containers were running before or after this query.

From the project root on the Jetson, repeat the read-only check with the pinned Jazzy image in [final_test.sh](../../../testing/integration/final_test.sh). The check maps no devices. The [client](../../../testing/integration/final_mission.py) observes the local course graph for three seconds and exits before the supervised execution method.

```bash
LIMO_COURSE_DOMAIN=93 bash testing/integration/final_test.sh check --instruction 'find the black box'
```

[Run context](context.txt) and [result](readiness.json) show exit 2 and graph_ready false. All eleven conditions from [037](../EXP_SEARCH_037/readiness.json) persisted. The [038](../EXP_MAPPING_038/procedure.md) client also requires exclusive online grid sources and a new /map_live sample. The increase to thirteen reflects added checks. The idle graph provides no evidence of a hardware defect.

Both navigation activation and physical mission launch still select limo003367. No physical trial took place. Before supervised operation on limo003520, verify the independent stop and measured command-loss response, commission the guarded route and sensor and navigation stack for this unit, then repeat the check and follow the [trial procedure](../../SAFETY_PROTOCOL.md).
