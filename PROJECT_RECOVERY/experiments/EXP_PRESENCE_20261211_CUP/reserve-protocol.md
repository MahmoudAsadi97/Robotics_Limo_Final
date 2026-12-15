# Additional hard-negative reserve

The initial held-out set contained 24 annotated negatives. Neither selected rule admitted any. Before inspecting additional pixels or predictions, reserve the next 96 unselected images in the same fixed hash ranking of the lookalike stratum. Each image has at least one annotated bottle, wine glass or bowl and no annotated cup. The runner must verify that the 96 content hashes are distinct and disjoint from all calibration, original evaluation and robot images. Apply only the stored thresholds, full frame 0.2 and full plus crops 0.5. Report new false admissions and concrete image identifiers. This follow-up was prompted by the small denominator in the original result. It is a separately reported specificity stress check with a different case mix. Precision and positive recall cannot be estimated from this negative-only reserve.

To reproduce, use the same local official annotations, archived detector and CPU environment as the original run. The score reader compares image hashes before inference and reads the thresholds from the original run file.

```bash
python3 -B testing/perception/prepare_coco_cup.py "$DATA/instances_val2017.json" "$DATA/reserve" --negative-reserve
cmp "$DATA/reserve/manifest.json" PROJECT_RECOVERY/experiments/EXP_PRESENCE_20261211_CUP/reserve_manifest.json
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
python3 -B testing/perception/cup_presence.py --model "$DETECTOR" --coco "$DATA/reserve" \
    --frozen-run "$DATA/new-run" --out "$DATA/reserve-run"
```

To reproduce the labeled-instance overlap diagnostics, run the following against the same COCO annotation file.

```bash
python3 -B testing/perception/inspect_presence_errors.py "$DATA/instances_val2017.json" "$DATA/reserve-run"
```
