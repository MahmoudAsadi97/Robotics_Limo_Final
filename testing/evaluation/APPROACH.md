# Visible-object approach study

This protocol scores the proposal's text-guided approach in a controlled course. It implements the paired design proposed in [decision D9](../../docs/edge_decisions.md). Agree one measured success radius and freeze the condition-specific time budget before testing. The original worksheet proposed 0.30 m.

1. Copy `approach_trials.csv` into the session folder. Give each setup a `pair_id` and record its start pose, text instruction, named object's unique ID and layout (including a distractor) in the session notes. Run the same setup under each configuration, for example pretrained, fine-tuned, and fine-tuned FP16. Interleave configuration order. D9 proposes at least 30 paired setups per configuration. Give repeated setups distinct repeat IDs.
2. Enter each attempted run, including failures. Start the clock when the instruction is issued. Record the **first** object within the agreed radius of the robot, using the same tape-measured reference points every time. Use the exact object ID, `NONE` for a verified run with no object in range, or an empty cell when evidence is missing. In the case of simultaneous entries, record uncertainty in the session notes and leave the first object blank.
3. End the trial on the first stop within the radius of an object, the time limit, physical contact or operator takeover. Record `end_reason` as `stop` (target stop), `wrong_stop` (other object), `timeout`, `collision` or `takeover`, elapsed seconds and the agreed positive time limit in seconds. Use collision and takeover flags of 1/0 for observed yes/no. Record collision on any contact. A safety intervention is a distinct LiDAR override episode. Record the count and cumulative distance driven in metres using reliable odometry. Leave unknown values empty. A complete log with no overrides yields a count of zero.
4. From the repository root, run the synthetic example. For robot data, substitute the filled sheet.

```sh
python3 testing/evaluation/score_approaches.py testing/evaluation/examples/approach_trials.csv
```

**Scoring.** Target selection is correct when the first object approached matches the instruction. Navigation success requires correct selection, the target stop within the time budget, and no collision or takeover. If the robot approaches the target then stops at a different object, use `wrong_stop`. Each configuration reports selection and navigation success, physical collision rate, mean interventions per trial, and interventions per metre (sum of episodes divided by sum of travelled metres for trials with both measurements). The zero-distance denominator produces a missing value.

Wilson 95% intervals accompany binary outcomes. Each configuration pair also reports matching observed trials, the counts where one succeeded and the other failed, and the exact two-sided McNemar p-value. Report the counts and missing observations with these statistics. The example rows are fabricated inputs for testing.

The binary safety-intervention rate is the fraction of trials with a known episode count that experienced at least one LiDAR override. Missing coverage remains unknown. Episode counts per trial and per metre quantify frequency within a run.


## Freeze a prospective three-configuration comparison

Use `trial_planner.py` before collecting outcomes. Prepare a private JSON design with two top-level fields. Enter actual held-out course conditions and measured model/deployment identities. A physical comparison requires the original pretrained reference, the local fine-tune and the optimized deployment of that fine-tune. Until those artifacts exist, planning and tests can use explicitly labeled synthetic designs. Planning confers no approval to move or collect a physical trial.

| JSON field | Required contents |
| --- | --- |
| `conditions` | List of objects with distinct `id`, `layout`, `start_frame`, `start_pose` as `[x_m, y_m, yaw_rad]`, exact `prompt`, unique target instance `target`, positive `radius_m`, positive `time_limit_s` and integer `repeats` ≥ 1. Use one radius for the pooled study. The layout must refer to a recorded arrangement including distractors and target position. Confirm the robot reset and lighting for each attempt. |
| `configurations` | Object with exactly the keys `pretrained`, `fine_tuned`, `edge_optimized`. Each value supplies a distinct `id`, `runtime`, `precision`, lowercase 64-digit `checkpoint_sha256` for the underlying source weights, and `deployment_sha256` for the executable artifact or frozen runtime/config manifest. The two references use FP32. The optimized deployment shares the fine-tuned source checkpoint digest and has its own deployment digest. Record calibration, engine/toolchain and hardware versions in that manifest. |

Generate the plan and an outcome sheet at two new paths. Both files are offline artifacts. The initial filled-in cells contain **planned conditions only**. All outcome fields begin empty. The frozen plan carries the design, seed, full trial order and condition/repeat IDs. The sheet includes the canonical plan hash so that scoring can detect rows copied from a different design or seed. If creation is interrupted, preserve the partial files and rerun the same design and seed at two new paths. Match the canonical plan hash before reconciling observations. To see the complete input shape with deliberately synthetic values, use the `design()` function in the [planner tests](test_trial_planner.py).

```bash
python3 testing/evaluation/trial_planner.py "$PRIVATE_DESIGN_JSON" "$NEW_PLAN_JSON" "$NEW_OBSERVATIONS_CSV" --seed 42
python3 testing/evaluation/score_approaches.py "$NEW_OBSERVATIONS_CSV" --plan "$NEW_PLAN_JSON"
```

Within each reset condition and repeat, the plan schedules each configuration once. Seeded hash ordering distributes setup repeats across the study. Two sets of three cyclic permutations assign all three configurations to each ordinal position equally over each full three-block set and cover all six orders over each full six-block set. An incomplete final set has at most one position-count difference. The balance applies across the full study. Repeated trials at one physical layout are correlated; retain condition-level breakdowns and interpret the existing exact paired test in light of its independent-pair assumption.

When a separately approved trial actually begins, set `attempted` to `1` and retain the row even if it is aborted or its observations are incomplete. Verify the setup, thresholds and artifact identities against run evidence; record time and actual execution order in the session log. A blank `attempted` cell means the trial has not started. A missing row is reported as `unreported`, and an existing unattempted row as `unattempted`. Neither enters the observed success, collision or intervention denominators. An attempted row with an unknown outcome still contributes to the attempted count and its metric's missing-observation count. The scorer validates row membership, declared target, time limit, radius, hashes and consistency; it cannot establish that the real robot actually ran with those settings. Save the frozen plan before scoring and keep all deviations with the operator notes. Omitting `--plan` preserves the legacy run-sheet format.
