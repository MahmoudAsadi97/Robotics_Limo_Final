# LIMO-NAV final integration preparation

Mahmoud requested mapping, navigation, obstacle avoidance, detection and typed instructions as the next engineering milestone. The command below exercises those interfaces in an isolated rehearsal on the Jetson. The proposal's final evaluation still requires the team-trained policy, real demonstrations and supervised visible-object approaches. The map adds a navigation reference for this request. Score a Nav2 route and a learned-policy approach separately. [Proposal and responsibilities](PROJECT_SPEC.md) · [Requirements matrix](REQUIREMENTS_TRACEABILITY.md)

## Run the combined rehearsal

From Mahmoud's checkout on the original Jetson:

```bash
cd /home/student/limo_nav_mahmoud_session
bash testing/integration/rehearse.sh models
```

This runs YOLO26n on two private archived images, sends literal text and the same decoded RGB to LeLaN when a unique target is supported, then starts an isolated Jazzy SLAM and planner rehearsal. The terminal prints a fresh temporary output directory containing both image-derived JSON reports, the negative control, the map and path report, diagnostic logs, and a Nav2-compatible PGM/YAML pair. All image processing stays local. The ROS container has loopback-only networking, private IPC, no robot devices and no running controller. The separate GPU worker checks its allowed compute devices. No step sends wheel commands.

On a Jetson with the pinned classroom image but without the private model assets, run `bash testing/integration/rehearse.sh replay` to feed the committed inference records into a fresh ROS rehearsal. The file-only model binding and map export checks also run with ordinary Python in the repository suite. On another host restore the ROS image and the documented compatible GPU runtime before trying their respective stages. The model runner accepts `ARTIFACTS`, `TEXT_SOURCE`, `OFFLINE_PACKAGES`, `DETECTOR_ONNX` and `REF_TREE` for alternative asset locations. [SSH handover](HANDOVER_NEW_SSH.md) · [Runner](../testing/integration/rehearse.sh)

## Stages and acceptance for hardware integration

| Stage | What runs today | Next physical test and evidence needed |
|---|---|---|
| 1. Typed instruction and object detection | The detector keeps bottle, cup and chair boxes at score ≥0.50, suppresses overlaps by class and preserves distinct objects. The selector checks noun, optional color and image side. Two matching objects, unsupported text or insufficient attribute evidence withhold the goal. The color diagnostic requires at least 70% saturated red or blue in the center half of the box. | Use labeled frames from the LIMO with one target, distractors, multiple same-class targets, absence and mixed lighting. Test the proposal's blue bottle with another bottle of a different color. Compare selected instance to human labels. The color rule is exploratory and a box can include background. |
| 2. Learned visual navigation | For a unique target the exact prompt and 640×480 RGB8 bytes go to the Stanford LeLaN GPU worker. Check prompt, digest, 24 finite velocity pairs and units before interpretation. In the rehearsal its first proposed action goes to the independent velocity evaluator. | Run report-only camera trials with fresh RGB and a target label fixed before inference. Quantify target verification time together with action age. Measure RGB/depth registration and associate target depth and pose at the image timestamp. Recover the authors' pretrained baseline or an approved substitute, then collect 30–60 real teleoperation demonstrations and train the project model. |
| 3. Mapping and localization | The real Jazzy slam_toolbox lifecycle node consumes synthetic scans, odometry and laser transforms. The fixture checks the known room dimensions, occupied walls, free interior, frame and resolution. A saved report exports to a trinary Nav2 map. | After supervised motion commissioning, record a controlled loop with timestamped scan and transforms. Verify map → fused odometry → base → laser continuity, compare two independently measured landmarks, then relocalize against the saved map and report position/heading errors. Agree hardware tolerances with Tofa before collecting scores. |
| 4. Navigation and obstacle avoidance | Real Nav2 NavFn plans to a stand-off goal derived from the detected image bearing and an explicitly synthetic depth and camera pose. It finds a clear path, detours around an inserted barrier and reports no path when the passage is sealed. A software follower checks its modeled footprint against the grid at each integration step. Separately the learned action is evaluated with clear, slowing, near, stale and missing scan inputs. | Test target-to-map projection with calibrated depth/TF first. Verify measured braking, loss-of-command stop and exclusive command ownership on a contained bench. During a supervised course trial compare the robot footprint, minimum clearance, actual detour, interventions and final stop with the plan. Investigate the existing short-range LiDAR returns before any masking. |
| 5. End-to-end approach and evaluation | Positive and negative cases run through one command. Saved outputs distinguish model actions, map routes, stopping decisions and simulated endpoints. Existing tools prepare paired trial sheets and score completed approaches. | Start with one synchronized teleoperated recording and audit its complete trajectory. After commissioning, run one supervised approach to a visible, labeled object. Record instruction, model and image identities, ROS timestamps, authority, scans, actions, odometry, endpoint and intervention. Then repeat identical held-out scenarios across pretrained, fine-tuned and optimized configurations. Report target and approach success, collision/intervention rates and edge metrics. |

The rehearsed path follower uses ideal kinematics and a conservative disc fitted to the classroom footprint. The three route cases use an exported SLAM grid with labeled barrier overlays. The learned horizon and Nav2 path are distinct outputs. Real depth, localization, moving-obstacle dynamics, a learned closed-loop trajectory, measured chassis response and a single verified command source remain physical integration work. Mahmoud supervises before any drive-capable startup. [Chassis commissioning](analysis/chassis_stop_readiness.md) · [Prior physical safety observations](experiments/EXP_REAR_TARGET_024/procedure.md) · [Evaluation protocol](../testing/evaluation/APPROACH.md)

## Individual checks

```bash
# Use a private local image, a supported class and any supported wording.
bash testing/integration/run_instruction.sh /path/to/frame.jpg 'Navigate to the blue bottle.' > /tmp/target.json
bash testing/integration/run_ros.sh /tmp/target.json > /tmp/plan.json
# A positive plan contains a synthetic map. Choose a new directory for the export.
python3 -B testing/integration/export_map.py /tmp/plan.json /tmp/limo-demo-map
python3 -B -m unittest discover -s testing/integration
```

An unsupported or missing target produces a reason and zero route requests. A ROS or model error exits nonzero. Debug the saved stage logs in the printed directory. The private images and models are described in the existing manifests. [Experiment results](experiments/EXP_INTEGRATION_025/procedure.md) · [Model manifest](model_manifests/lelan.md)

The team mapping and Nav2 packages provide the physical integration points. The rehearsal uses the installed mapper defaults with explicit frame, range and update overrides, and a smaller planner configuration using known space. The classroom costmap and controller require their own supervised tests. [Team mapping configuration](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/94bd510799fc8610829c3c3d4b08ca261a932267/source/limo_mapping/config/mapping.yaml) · [Team Nav2 configuration](https://github.com/mahmoud-oscar-tofa/limo_nav/blob/fc7daa6ce84b959bc97489f7fb3bd514d49f907d/source/limo_nav2/config/nav2_params.yaml)
