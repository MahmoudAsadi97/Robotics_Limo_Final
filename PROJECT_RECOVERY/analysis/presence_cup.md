# Can the archived detector admit a cup request?

The full-frame detector admitted **9 of 24** cup-annotated held-out COCO photographs at its calibration-selected threshold of 0.2. It also admitted **8 of 96** images in a separate hard-negative reserve. On LIMO images it admitted two of seven cup-present frames and rejected the sole cup-absent frame. These results leave both missed cups and incorrect admissions. This gate has insufficient evidence for authorizing robot motion. [Held-out and transfer metrics](../experiments/EXP_PRESENCE_20261211_CUP/run/metrics.json) · [Hard-negative reserve](../experiments/EXP_PRESENCE_20261211_CUP/reserve/metrics.json)

## Fixed experimental design

The archived model is an Ultralytics YOLO26n ONNX export with a 320 × 320 RGB input and a COCO detector head. The existing CPU replay supplied letterboxing, the output class map (cup index 41), and model identity. The earlier archived tiling experiment enlarged the initial left, center and right cup candidates, yet all three remained below 0.5. We compared the full frame with a second method that retains the best cup candidate across the frame and overlapping 320 × 320 crops. Cup must win its candidate row. Box coordinates are clipped to image content and mapped back to source coordinates. [Source and attribution](../ARTIFACT_MANIFEST.md) · [Scoring implementation](../../testing/perception/cup_presence.py)

Select 48 official COCO2017 validation images for calibration and 48 disjoint images for evaluation by fixed hash rank. Each set has 24 images with noncrowd cup boxes, 12 annotated noncup images containing bottle, wine glass or bowl, and 12 other annotated noncup images. For each configuration, maximize calibration recall subject to zero observed false admissions on the declared threshold grid. The thresholds were 0.2 for full frame and 0.5 for full frame plus crops. Freeze these before evaluating either held-out or LIMO scores. [Prespecified procedure](../experiments/EXP_PRESENCE_20261211_CUP/procedure.md) · [Public image IDs, boxes, licenses and SHA-256](../experiments/EXP_PRESENCE_20261211_CUP/coco_manifest.json)

## Held-out evaluation

| Configuration | Threshold | Cup recall | Precision on this sample | False admissions | Admitted positives with top box IoU ≥ 0.5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full frame, archival setting | 0.5 | 3/24 (12.5%) | 3/3 | 0/24 | 3/3 |
| Full frame, calibrated | 0.2 | 9/24 (37.5%) | 9/9 | 0/24 | 7/9 |
| Full frame plus crops, calibrated | 0.5 | 9/24 (37.5%) | 9/9 | 0/24 | 7/9 |

Seven positive IDs were shared between the two calibrated methods. The best cup box failed the IoU check on two admitted positives in each method. Presence of an annotated cup somewhere in a photograph is a less demanding test than identifying its position. The 50% target prevalence was set by sampling, so these observed precisions do not predict deployed precision. [All original per-image cup scores, boxes and IDs](../experiments/EXP_PRESENCE_20261211_CUP/run/scores.jsonl)

## Independent hard-negative check

After the initial zero count on only 24 negatives, the two selected rules were frozen for a new check on the next 96 unselected annotated lookalike negatives. The experiment verified that none shared image bytes with previous partitions. Full frame admitted **8/96 (8.3%)**. Full frame plus crops admitted **5/96 (5.2%)**. The reserve contains no labeled positives and estimates neither recall nor precision at a deployment prevalence. “Negative” means COCO has no cup annotation in that photograph. Some unmatched predictions may indicate an unannotated object. [Reserve selection](../experiments/EXP_PRESENCE_20261211_CUP/reserve-protocol.md) · [Reserve scores](../experiments/EXP_PRESENCE_20261211_CUP/reserve/scores.jsonl)

There is direct evidence of category confusion. On image 511453, both selected cup boxes closely covered a labeled bottle, with IoU 0.91 and 0.96. On image 560011 the admitted full-frame cup box overlapped a labeled bowl at IoU 0.89. A high cup score can therefore refer to a different labeled object. [False-admission boxes matched to COCO instance IDs](../experiments/EXP_PRESENCE_20261211_CUP/reserve/false_admissions.json)

## External transfer to the archived LIMO images

The full-frame rule admitted **2/7** cup-present images at 0.2. The two later center views scored 0.4543 and 0.8236, and the 0.5 archival setting admitted only the latter. The crop rule retained a score of 0.4360 on the earlier right-labeled case and 0.2464 on the earlier center-labeled case. Its public calibration threshold of 0.5 admitted **1/7**. Both rejected the sole absent frame. Seven photographs have only coarse original position labels. One historical negative provides very little information about false admissions in a new room. No COCO or LIMO threshold was selected on these robot frames. [Source camera and label inventory](../REFERENCE_INVENTORY.md) · [Transfer scores with box coordinates](../experiments/EXP_PRESENCE_20261211_CUP/run/scores.jsonl)

All calls used ONNX Runtime 1.16.3 CPUExecutionProvider and OpenCV 4.2.0. Full and cropped scoring took 759 detector calls on the initial 104 images, followed by 708 calls on the reserve. The complete multi-view score took a median of 406 ms on the eight archival LIMO images, including crop handling but excluding JPEG decode and ROS transport. This is exploratory wall time under shared-host load. Image-level class scores provide no evaluation of color qualifiers, same-class distractors, physical stopping, or the end-to-end ROS deadline. Both numeric threshold choices remain offline experimental configurations.
