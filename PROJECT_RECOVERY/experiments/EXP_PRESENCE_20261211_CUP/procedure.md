# COCO2017 calibration and separate cup-presence checks

**Frozen before inference.** Compare full-frame YOLO26n with the best score across the full frame and its native-resolution 320-pixel crops at 160-pixel stride. Include border-aligned windows, deduplicating repeated windows. The historical four-frame tiling experiment increased scores on three cup-labeled frames to 0.2464, 0.0803 and 0.4360, all below its fixed 0.5 gate. The experiment here measures false admissions as well as recall.

From the official COCO2017 validation annotations, select 24 images with noncrowd cup boxes, 12 annotated noncup images containing bottle, wine glass or bowl, and 12 other annotated noncup images for each of two disjoint partitions. Exclude images containing crowd cup annotations. Rank eligible image IDs within each stratum by SHA-256 of a fixed experiment seed plus image ID, taking the first quota for calibration and the next for evaluation. This case-control prevalence of 50% is imposed by design. “Negative” means no COCO cup annotation. Unlabeled objects, detector pretraining overlap, semantically similar scenes and background shift remain possible.

The score is the largest cup score among valid boxes whose winning category is cup. Treat the previously used threshold 0.5 as the baseline. For each configuration, select a single operating threshold from {0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9} using calibration images only. Among thresholds with zero calibration false positives, maximize recall and break ties toward the higher threshold. If none qualify, inhibit admission. Compare fixed and selected thresholds on the independent evaluation partition. Report image-level precision, recall and false admissions. Record whether the highest-scoring box on each admitted positive overlaps a labeled cup at IoU ≥ 0.5. Assess the frozen rules on all eight archived cup frames as an external transfer check. Their coarse horizontal labels do not specify boxes. Archive outcomes are already known from earlier work and do not enter the threshold calculation. This is a CPU replay experiment.

## Reproduction on CPU

The COCO annotations are distributed from the COCO public S3 bucket. Use its HTTPS path-style endpoint with certificate verification. The local payload used here is in `/home/student/.local/share/limo-coco-presence.ehGhrdQJ`. Only the compact manifest, metrics and numeric score records are in the checkout. The manifest includes per-image source URLs, SHA-256 digests, COCO image license identifiers and annotated cup boxes. [COCO download page](https://cocodataset.org/#download) · [COCO image terms](https://cocodataset.org/#termsofuse)

Set `DATA` to a new private data directory, `DETECTOR` to the checked archived YOLO26n ONNX and `ROBOT_INPUTS` to the eight-image historical replay directory. A CPU-compatible ONNX Runtime, NumPy and OpenCV are required. The session reused the isolated CPU packages described in the environment audit. The original model and archived inputs can be recovered from [the artifact manifest](../../ARTIFACT_MANIFEST.md).

```bash
curl -fL --retry 2 https://s3.amazonaws.com/images.cocodataset.org/annotations/annotations_trainval2017.zip \
    -o "$DATA/annotations.zip"
printf '%s  %s\n' 113a836d90195ee1f884e704da6304dfaaecff1f023f49b6ca93c4aaae470268 "$DATA/annotations.zip" | sha256sum --check
unzip -p "$DATA/annotations.zip" annotations/instances_val2017.json > "$DATA/instances_val2017.json"
python3 -B testing/perception/prepare_coco_cup.py "$DATA/instances_val2017.json" "$DATA/selected"
cmp "$DATA/selected/manifest.json" PROJECT_RECOVERY/experiments/EXP_PRESENCE_20261211_CUP/coco_manifest.json
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
python3 -B testing/perception/cup_presence.py --model "$DETECTOR" --coco "$DATA/selected" \
    --robot "$ROBOT_INPUTS" --out "$DATA/new-run"
```

The previous replay's historical input directory used here was `/home/student/limo-edge-artifacts.vaDkd2GH/archive`. The specific private CPU dependency path was `/home/student/.local/share/limo-nav-offline-20261211/packages` added to PYTHONPATH. For another robot, restore the pinned packages for its architecture or run on a CPU workstation. Model admission here only records candidate numeric outputs. The experiment has no ROS endpoint or control authority.

On a restore, `ROBOT_INPUTS` can also be the root of the isolated extraction of `LIMO-NAV-full-backup-test_V`, which contains `Labo_ROS_Mahmoud_Tofa_Oscar/`. The runner reads the eight source member names and original label values from the tracked previous replay and checks the images by content hash.
