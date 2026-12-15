# What the LeLaN action reveals about a missing cup

On the one archived frame labeled **cup absent**, “Approach the cup.” produced a first action of **0.105 m/s forward and +0.060 rad/s yaw**. Forward suggestions on the seven original frames labeled cup present ranged from 0.043 to 0.165 m/s under the same instruction. The absent case fell inside that range. The network supplies a trajectory of velocities with no target-presence probability. Its output on this evidence cannot serve as a confidence score for admission to the motion controller. [Raw predictions](../experiments/EXP_GROUNDING_20261211_CUP/run/predictions.json)

A frozen external Mobiπ LeLaN ran FP32 on the Jetson GPU. Eight source photographs yielded 16 views after horizontal reflection. Each view received three instructions under identical preprocessing. The 48 paired cases were replayed in reverse order, for 96 complete forward passes. Both runs produced identical 24-step horizons for every case. The archived instruction on the eight original views also reproduced the prior historical-frame FP32 replay exactly. The images came from one small historical collection and include just one labeled absence. [Protocol](../experiments/EXP_GROUNDING_20261211_CUP/procedure.md) · [Manifest with image and label digests](../experiments/EXP_GROUNDING_20261211_CUP/cases.json)

## Holding the pixels fixed

| Change from “Approach the cup.” | Paired views | First-turn category changed | Median absolute first linear change | Median absolute first yaw change |
| --- | ---: | ---: | ---: | ---: |
| Same referent, bare noun “cup” | 16 | 2 | 0.0114 m/s | 0.0250 rad/s |
| Same wording, noun changed to “bottle” | 16 | 3 | 0.0302 m/s | 0.0201 rad/s |

The yaw change from shortening the instruction to the same referent was comparable in magnitude to the noun substitution. These measured differences establish sensitivity to the words. The archive supplies no bottle labels, so the 16 bottle cases contribute only to the paired sensitivity comparison. The first-turn categories use the previous ±0.01 rad/s straight band. The two orientations of each source photograph remain dependent. [Paired per-view differences](../experiments/EXP_GROUNDING_20261211_CUP/analysis.json)

## Holding the instruction fixed

For the seven frames labeled present, the archived instruction matched the expected bearing in **1/7 original views** and **3/7 mirrored views**. The bare-noun instruction matched **1/7** and **2/7**, respectively. Both lateral originals elicited left turns from the original command, and their mirrors both elicited right turns. The model was correct in both orientations for the left-labeled source and wrong in both orientations for the right-labeled source.

Reflection also flipped the yaw on the absent frame, to **−0.071 rad/s** while forward speed increased to **0.160 m/s**. A plausible-looking response to horizontal reflection can therefore occur with no annotated cup in the image. With the bare-noun command the same absent frame elicited 0.163 m/s forward in the original view and 0.165 m/s in the mirror. No action was sent to ROS. [Absent cases and annotated bearings](../experiments/EXP_GROUNDING_20261211_CUP/analysis.json)

For evaluation, keep separate labels for requested-object visibility, target identity, predicted approach actions and safety vetoes. A held-out set with fresh absent-target scenes, lookalikes and multiple independently positioned targets is needed to evaluate any proposed admission rule. The current evidence supports independent target verification before a policy proposal reaches the LiDAR guard. Historical position labels and mirrored pictures alone cannot establish navigation success, safety efficacy, or a calibrated absence threshold.
