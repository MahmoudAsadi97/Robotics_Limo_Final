# LIMO-NAV mission evaluation

Draft for team review under [issue #33](https://github.com/mahmoud-oscar-tofa/limo_nav/issues/33). Use it to compare the same missions across model configurations. The included three trials are synthetic and exercise the calculations.

From the repository root, run the example checks and generate a per-trial and per-configuration JSON report with Python 3.8 or newer.

```sh
cd testing/evaluation
python3 -m unittest discover -p test_metrics.py -v
python3 compute_metrics.py examples/run_sheet.csv examples/events.csv
```

## Plan the trials

Copy `run_sheet.csv` for each configuration. It contains the 17 planned trials from #33.

| Scenario | Trials per configuration | Observation |
| --- | ---: | --- |
| Full mission | 10 | Bottle, cup, backpack, laptop and chair, each at two marked placements |
| Target absent | 2 | Target missing. Observe search exhaustion and return to the start |
| Keep-up | 5 | The user stops twice while being guided. Observe the robot's actual stop and subsequent resume each time |

Keep the room layout, distractors, start pose, placements, spoken prompts, time budget and pause locations the same across configurations. Record them with the session, along with software/model versions and the Jetson power mode. Interleave configuration order. Prefix run IDs with the configuration when combining sheets. Keep every attempted trial, including timeout, collision and operator takeover. Rows with no events are listed as pending.

Issue #33 covers the full mission. For the proposal’s visible-object baseline, use [the paired approach protocol and scorer](APPROACH.md). Section D9 of [the branch decision record](../../docs/edge_decisions.md) proposes a separate paired study of the visible-object approach with a 0.3 m success radius and at least 30 paired trials per configuration. Use the same start poses and placements across variants for that comparison. The full-mission thresholds below come from [the mission acceptance criteria](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/docs/docs/expected_result.md). Agree the protocol and thresholds with the team before collecting results.

## Capture and annotate a session

1. Assign the speaker, safety operator and logger. Give each trial its own recording and run ID. Start recording before the command and stop after the final stop, including the return on a failed search. With ROS 2 and the MCAP storage plugin available, record the published topics with `ros2 bag record -s mcap -o "$run_id" /mission/state /mission/target_class /mission/target_pose /safety/intervention /tf /tf_static /user/distance /odom`. Keep the recording and observer notes on shared storage.
2. Enter all positions in metres in the same room/map coordinate system. `start` is the recorded ground-truth start and `return` the base position on returning to that spot. `object` is the tape-measured target and `estimated` the robot's map estimate. `stop` is the final base position after guiding. Use the same footprint reference in all trials. Leave missing or inapplicable coordinates empty.
3. Enter `1`, `0` or empty (unknown) for the observation flags. `guide_completed` records whether the user reached the requested object unaided and the robot stopped facing it. For keep-up trials, also check that the robot waited and resumed when the user caught up. `collision` is any contact and `takeover` any operator intervention in driving. Mark `safety_log_complete=1` after confirming the intervention logger was active throughout and its output was captured. A verified silent logger then yields zero interventions.
4. Follow [the MCAP import instructions](MCAP.md) to extract recorded messages and combine manual annotations. Alternatively normalize replay and observer annotations into an events CSV using the exact header in `examples/events.csv`. Use a common clock, e.g. seconds from recording start, for all events in one run. Rows must be chronological within a run. Reconcile conflicting observations with the session notes before scoring. Preserve raw bags.

| Event | Record when |
| --- | --- |
| `trial_start`, `trial_end` | Issue the command and observe the end of the run. Use end value `ARRIVED`, `FAILED` (after returning), `TIMEOUT` or `ABORTED`. |
| `command` | First accepted target class. Use an empty value for observed rejection or no response through the observation window. Omit the event if command evidence is missing. |
| `search_start` | First entry into search. |
| `search_found`, `search_exhausted`, `search_aborted` | One decisive outcome per trial. For a present target, verify the confirmed object was the requested one. Code a wrong confirmation or interrupted attempt as `search_aborted` and give the reason in `value`. For an absent target, distinguish a false `search_found` from confirmed exhaustion and unrelated navigation failure. Include intervening retries in elapsed search time. |
| `intervention` | One distinct safety intervention episode. Keep the reason in `value`; combine repeated messages for the same episode. |
| `follower_lost`, `robot_stopped` | During a planned guide pause, log the first out-of-range (>1.5 m) or lost reading and the first subsequent physical stop for that pause. Use observer/video or synchronized odometry. Record the stop criterion alongside the session and apply it consistently. This yields response latency from the loss signal. Assess the tracking delay from the actual user stop separately. |

## Read the report

Command success compares the accepted class with `expected_class`. Search success means finding the requested target for present trials, or exhausting the search for absent trials. For the latter, `absent_mission_success` additionally requires the right command, a `FAILED` end, return within 0.3 m of start and a collision- and takeover-free run. Guiding succeeds when the observer confirms completion, the robot reports arrival within 0.5 m of the target, and collision and takeover flags are clear.

Search and total time use their respective event pairs. Position errors are Euclidean distances in metres. Stop response is scored per observed pause. The report compares logged episodes with two expected per keep-up trial. An unpaired loss yields a missing stop latency. Investigate missing observations before interpreting success rates, including incomplete search/command evidence and missed stops. A recorded failure counts even if other fields are missing.

Per-configuration summaries give observed counts and missing counts, means for continuous measurements, and successes, denominators and 95% Wilson intervals for observed binary outcomes. Report the fractions alongside timing and distance means. Repeated pauses within a trial are correlated, so treat per-pause intervals as descriptive. Keep target-absent search outcomes separate when reporting search success for present objects.

| Full-mission measure | Proposed target to confirm with the team |
| --- | --- |
| Command and present-target search | Correct command ≥90%; target found ≥80%; search within 180 s |
| Location and return | Object position error ≤0.3 m; return within 0.3 m |
| Guide and keep-up | Guide success ≥80%; final distance ≤0.5 m; stop response ≤2 s |
| Safety and mission duration | Zero collisions; report interventions and elapsed time per run |

Running the synthetic examples verifies the scoring path. Team review, synchronized observations from a physical trial and measured robot outcomes are still required for the project evaluation.
