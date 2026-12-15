# EXP_MASKED_TRAIN_001 · CPU rehearsal of observed-prefix supervision

On 11 December 2026, two isolated CPU processes exercised training and checkpoint reload on three deliberately synthetic trajectories. Each trajectory had 26 RGB windows and 348 recorded action pairs, with four explicitly zero first-step commands. The split placed one trajectory in each of train, validation and held-out test. The complete-window converter would retain three windows and zero first-step stop cases per trajectory. [Input generation and full-window comparison](../../dataset_manifests/masked_tail_example.md) · [Frozen synthetic manifest](manifest.json)

| Measurement | Result |
| --- | ---: |
| Epoch 1 validation normalized velocity MSE | 0.022579 |
| Epoch 2 validation normalized velocity MSE, selected for reload | 0.022201 |
| Held-out MAE, observed horizon pairs | 0.069758 m/s, 0.031778 rad/s |
| Held-out first-action MAE, 26 windows | 0.062317 m/s, 0.018564 rad/s |
| Held-out first-action MAE, four stop-labeled windows | 0.067440 m/s, 0.095408 rad/s |
| Fit process | 25.09 s, 1,469,816 KiB peak RSS |
| Scoring process | 16.66 s, 1,718,980 KiB peak RSS |

The held-out model received identical solid-color observations and text throughout its synthetic trajectory. The four stop-labeled frames still elicited a nonzero command. Their stop-target errors give the magnitudes of this constant first prediction. Independently aggregating the signed target commands and those magnitudes in ordinary Python reproduced the evaluator's 26-window first-action MAEs within 0.000001. Counting window lengths directly yielded 26 first-step pairs down to 3 final-step pairs, totaling 348. The trajectory-level macro horizon MAEs matched the mean of the per-trajectory rows. These checks cover bookkeeping, masking and local checkpoint compatibility. Physical stopping performance, generalization and official fine-tuning remain unmeasured. [Held-out report](held_out.json) · [Consistency checks](validation_checks.json)

## Reproduction

Use the model distribution, CLIP and EfficientNet dependency identities in the [model manifest](../../model_manifests/lelan.md). This run used the frozen Stanford checkpoint SHA-256 `654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48`, image ID `sha256:b1b713d9c0dcdb03d25a6fbe79c302f31257fe4301edccc5e8251a7cfe55b305`, Python 3.8.10 and PyTorch 2.2.0. The separate scoring process verified the checkpoint and dataset hashes against the local training record before reloading the model. Both CPU processes had affinity to cores 0 and 1, two PyTorch threads, a 3 GiB memory limit, no network, empty CUDA visibility and the ordinary `runc` runtime. Only a private external output directory was writable during fitting. No ROS runtime, devices, actuation or physical experiment were involved. The captured stderr includes incidental requests/transformers/cache and nested tensor warnings.

The executable source snapshot and its file digests are recorded in [source.json](source.json). The [patch](source.patch) from commit `2c283be2e0b202f9082fa290ce66c932dfc38791` reconstructs the exact four source files in an isolated directory. The working snapshot used by both containers remained read-only. To restore it, run from a checkout containing the base commit.

```bash
EXP_DIR="$PWD/PROJECT_RECOVERY/experiments/EXP_MASKED_TRAIN_001"
export SOURCE_SNAPSHOT="$(mktemp -d)"
git archive 2c283be2e0b202f9082fa290ce66c932dfc38791 code/demonstrations/prepare.py code/demonstrations/finetune.py code/demonstrations/evaluate_actions.py code/edge_benchmark/lelan_baseline.py | tar -x -C "$SOURCE_SNAPSHOT"
patch -s -d "$SOURCE_SNAPSHOT" -p1 < "$EXP_DIR/source.patch"
```

Set `EDGE_ASSETS` to the verified offline asset directory containing `lelan/`, `clip/`, `deps/` and `lelan_finetuned.pth`. Set `MASKED_DATASET` to the newly built synthetic `masked/` dataset. The run writes its 705,175,801-byte checkpoint only to a new external location. The measured output checkpoint SHA-256 was `c692bb2446860036138b4960b0783a5fe4e92074aa625d1716225488c6feaabe`. Preserve its measured parameters, runtime and digest on reruns and report deviations. Use the same input manifests to compare results. The saved checkpoint and all observations in this experiment represent artificial data and must be excluded from deployment.

```bash
export MASKED_RUN_PARENT="$(mktemp -d)"
export EDGE_ASSETS MASKED_DATASET
bash "$EXP_DIR/run_cpu.sh" fit > "$MASKED_RUN_PARENT/fit.log" 2>&1
bash "$EXP_DIR/run_cpu.sh" score > "$MASKED_RUN_PARENT/held_out.json" 2> "$MASKED_RUN_PARENT/score.log"
```

[Training provenance](training.json) · [Epoch losses](losses.jsonl) · [Fit process log](fit_stderr.txt) · [Scoring process log](score_stderr.txt)
