# Demonstrations and provenance

No qualifying physical teleoperation bags were supplied. The nested project contains stationary labeled frames and scans. A stopped robot, an image archive, a public prompt pair, and a synthetic bag each lack expert approach trajectories. Official training/validation/held-out counts are presently unmeasured with zero local qualifying recordings inventoried.

Use a separate private folder per dataset version. Record the operator and supervisor, experiment approval, robot identity and steering mode, course and layout ID, object instance and position, distractors, lighting, start/stop definition, actual expert interface, safety events, bag SHA-256, frame IDs, received vs header clocks, software and QoS. Resolve robot-specific topic names once per acquisition. Keep clips from the same raw route or setup in the same group. Maintain a collection balance table by target and layout before freezing the split.

The index header is `trajectory_id,group_id,bag,instruction`. Paths may be relative to the index. Use one MCAP per retained trajectory and one instruction per bag. Verify the action stream is the expert planar Twist in m/s and rad/s; distinguish the supervised/requested labels from post-safety output and odometry. Record all three where available. During recording preserve periodic expert commands including stationary periods. Isolated sparse commands will create gaps and cause missing windows. Exclude unsafe/recovery intervals and aborted demonstrations before assigning training status; keep the original bag and exclusion reason. Segment only at documented boundaries and retain the original group ID.

## Convert

```bash
python3 code/demonstrations/prepare.py "$DEMO_INDEX" "$NEW_DATASET" \
  --rgb-topic "$RGB_JPEG_TOPIC" --action-topic "$EXPERT_TWIST_TOPIC" \
  --instruction-topic "$TEXT_TOPIC" --max-action-age-ms 100 --seed 42 --provenance physical
```

The example maximum label age is an experimental parameter. Verify receipt jitter, camera header offsets and command periods before freezing it. The converter uses MCAP recorder nanoseconds on all three topics because Twist and String have no headers. This establishes ordering at the recorder and leaves camera transport latency as a possible alignment bias. It decodes each RGB JPEG, matches the recorded text and takes the last observed command at each of 24 successive 333 ms grid points. Each point must have a sufficiently recent label. The default v1 format discards incomplete horizons, never pads past the last action, and reports total frames and retained windows per trajectory. A short demonstration may yield zero windows; record at least 7.659 s of relevant action coverage after candidate input frames, or use the opt-in v2 observed-prefix format described below. Inspect windows around stops before training.

Seeded hash ranking assigns roughly 70/15/15 by independent group (at least three), with at least one group in each split. Group sizes may differ. Copied bags and identical retained RGB payloads across splits fail validation. Label other forms of overlap (reencoded clips, shared sessions, repeated physical layouts) with the same group ID before conversion. Freeze the complete version, digest and train/validation/test assignment before training. Adding demos creates a new version and can change assignments. `manifest.json` is written last. Keep incomplete outputs for investigation and use a fresh destination for a retry.

## Optional terminal-window supervision

Add `--masked-tails` to the same conversion command in a fresh dataset directory to retain measured action prefixes. Version 2 uses the same fixed 24-pair policy head and 333 ms grid. For each eligible image, the target at grid time *t* is the latest expert command received at or before *t*. Its recorder timestamp must be at least the first confirmed instruction timestamp. Stop the prefix at the last observed command in its continuous segment. The segment ends before any consecutive raw command timestamps separated by more than `--max-action-age-ms`, including gaps between otherwise valid grid labels. An image in the gap or beyond the last message is excluded. On resumption, a new prefix can begin in the new segment. No label crosses a bag boundary. Inspect raw inter-command intervals before selecting the age limit. A small limit on a sparse expert stream may leave mostly one-step supervision; the step counts reveal that outcome.

Each v2 window stores only its 1–24 actually supported pairs and their recorder timestamps in `action_source_ns`. A first-action stop is exactly an observed expert `[0, 0]`. Silence, run termination and unavailable labels never imply a stop. A single-frame policy conditions on RGB at the start of each window. Future action coverage need not imply continuous camera availability. Investigate camera gaps and acquisition/receipt delay separately.

Both training and evaluation read v1 full-window manifests and v2 observed-prefix manifests. The training batch uses an internal prefix mask and selects observed pairs *before* arithmetic. Loss is the mean of squared component errors divided by the corresponding velocity scale squared. Epoch loss and validation checkpoint selection weight batches by observed pair counts. Held-out reports give support per horizon step, observed first-action stop count, first-action MAE for those stopped windows (null if none), and separate first-action and observed-horizon MAEs for every trajectory. The macro horizon MAE weights each held-out trajectory equally. The model still outputs all 24 pairs. Use a single locked manifest when comparing models, because complete-window and masked-window losses have different coverage and denominators. [Synthetic retention check](masked_tail_example.md)

## Train and evaluate

```bash
python3 code/demonstrations/finetune.py "$NEW_DATASET" "$INITIAL_WEIGHTS" "$NEW_TRAIN_RUN" \
  --weights-sha256 "$WEIGHTS_SHA256" --provenance physical --device cuda \
  --epochs 5 --lr 0.0001 --batch-size 16 --seed 42
```

Use the checked out LeLaN, CLIP and EfficientNet versions and runtime in the [model manifest](../model_manifests/lelan.md). Execute offline with only course files mounted. The trainable action head takes frozen RGB/text features; the supervision loss is MSE of the 24 velocity pairs normalized by 0.5 m/s and 1 rad/s. These are representable model ranges, not permitted test speeds. The local objective uses the recorded expert actions in place of the release's in-the-wild weak supervision. Select the epoch with the lowest validation loss. The runner does not load test frames during fitting. Save the full compatible state dictionary, initial and final hashes, epoch losses, batch size, seed, time, provenance and dataset identity. Start with the academic baseline or clearly identify an externally adapted initialization. Use the same input/precision convention at evaluation. Report held-out per-trajectory action error and initial turn/target selection separately from eventual physical success.

Official training and final scores require approvals, real data and independent held-out trials. The synthetic training rehearsal is recorded separately in the [experiment index](../EXPERIMENT_INDEX.md). [LeLaN training implementation](https://github.com/NHirose/learning-language-navigation/blob/a41d478cb966eabce78af2b79e6cbfef3aebd589/train/vint_train/training/train_utils.py)

## Handoff from the existing team recorder

The recorder at 729bf49 writes `traj_id,instruction,target_class,start_x,start_y,start_yaw,success,bag_path`; bag_path names a rosbag directory. For the converter, copy traj_id and the exact instruction, supply the operator-reviewed group ID and identify the single .mcap belonging to the trial. A split bag must be combined and audited offline before use. The recorder's current topic list has /cmd_vel and omits the dedicated expert source. If that deployment uses the team's collision monitor, /cmd_vel contains filtered actions. Ask Tofa to include the verified expert source and retain guard output, scan and intervention events. A guarded-command recording cannot silently become expert supervision. Current available refs and source trees contained no qualifying bags.

For a locally fitted checkpoint use `evaluate_actions.py DATASET WEIGHTS --weights-sha256 DIGEST --provenance physical --training-record RUN/training.json`. Both dataset and weight hashes must match the training record. Use `--external-baseline` for independently sourced pretrained weights. Report per-trajectory first-step and horizon MAE, then macro-average trajectory horizon errors in native units. Reserve the held-out split for the locked comparison.

Use the [recording planner](recording.md) to prepare the six distinct verified streams and a quoted MCAP recording plan for the next separately approved teleoperation trial.
