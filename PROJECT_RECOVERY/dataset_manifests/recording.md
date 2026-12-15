# Plan one teleoperated demonstration

[`record_plan.py`](../../code/demonstrations/record_plan.py) generates a collection proposal from explicit topic names and message types. It runs with Python 3.8+ and the standard library, reads a local JSON file and prints JSON. The output includes an argument list and a shell-quoted `ros2 bag record` command for a human operator. Generating a plan creates no bag, connects to no ROS graph and issues no approval.

## Prepare the plan offline

From the project checkout, use an existing private directory for the proposed configuration and plan. Choose fresh filenames. Populate the configuration between these two commands. The resulting plan always has status `AWAITING_HARDWARE_TEST_APPROVAL`.

```bash
python3 code/demonstrations/record_plan.py --template
python3 code/demonstrations/record_plan.py --config "$PRIVATE_DEMO_CONFIG"
```

The template gives each role a required message type and an unset endpoint. `experiment_id` references the specific proposed test; `trajectory_id` identifies one uninterrupted demonstration; `group_id` binds related trajectories to one split. Use the same group for clips from a shared route/setup. Set `instruction` to the exact text expected on the recorded instruction stream and `output_parent` to an absolute path on the intended recorder. The output path is `output_parent/trajectory_id`. The operator verifies that this destination is new before any authorized recording. `config_sha256` identifies the canonical JSON configuration, including its text and endpoints.

| Required role | Expected data and responsibility |
| --- | --- |
| `rgb` | Forward camera `sensor_msgs/msg/CompressedImage`. Confirm JPEG RGB payload, frame and timestamp before conversion. |
| `instruction` | `std_msgs/msg/String` from the identified instruction source. ROS owner confirms this stream contains the planned text for the entire trajectory. |
| `expert_velocity` | `geometry_msgs/msg/Twist` from the verified teleoperation request source, upstream of arbitration/safety. This is the supervised action label. |
| `guarded_velocity` | Separate `geometry_msgs/msg/Twist` or `TwistStamped` on the confirmed final safety-restricted path. Use this to annotate interventions and compare requested vs allowed motion. |
| `odometry` | `nav_msgs/msg/Odometry` to characterize actual base movement/stop and review stationary intervals. |
| `scan` | `sensor_msgs/msg/LaserScan` for independent safety context and timing. |

Add other observed endpoints to `extra_topics` as `{"name":"/verified/topic","type":"package/msg/Type"}`. For the existing team workflow, confirm `/tf`, `/tf_static` and the detection stream used by its bag checker, plus the intervention/e-stop event streams available on the specific robot. Keep requested, guarded and odometry streams distinct. A type-compatible topic name alone does not establish label provenance. For each required endpoint, save node/publisher ownership, topic type and QoS in the private graph evidence. In particular, determine where the base actually subscribes and what source owns teleoperation. Record observed publish rates and whether the expert source sends periodic zeroes. Unstamped Twist and String rely on recorder log time; review camera-header vs recorder time and transport offsets.

The team recorder at `729bf49` records camera, odometry, TF, `/cmd_vel`, detections and text. Its `bag_path` refers to a rosbag directory. Its instruction publisher prepares `Go to the <class> in front and stop.` It does not record a separate expert request by default. In the reviewed safety branch `31eccdd`, `/cmd_vel` is the collision-monitor output. Either name could differ on the actual robot. Coordinate a single recorder with Tofa and a separately verified instruction stream. Use only the planned, approved acquisition route. The generated option `--topics` selects explicit streams on Jazzy, and `-s mcap` requires an available MCAP storage plugin. [Team recorder](https://github.com/mahmoud-oscar-tofa/limo_nav/tree/729bf49/source/demo_recording) · [Jazzy ROS 2 recording CLI implementation](https://github.com/ros2/rosbag2/blob/jazzy/ros2bag/ros2bag/verb/record.py)

## Ownership of the private collection record

| When | Who supplies the evidence | Fields and interpretation |
| --- | --- | --- |
| Before a physical experiment | Operator, present supervisor and ROS/safety owner | Link the separate specific approval and safety precheck, identify people and robot, steering mode, ROS domain, validated endpoint route/QoS and runtime versions. Record approved duration, speeds, stopping method, watchdog and boundaries in `approved_limits` or its linked proposal. Record target instance, distractors, lighting, start pose and agreed success radius. All actual-observation fields start `null`. |
| During and immediately after an approved trial | Operator and observer | Record actual start/end UTC, condition changes, stop reason, outcome, interventions and observer notes. Physical presence, emergency-stop readiness and approval must hold throughout the trial. A repeated trial requires a new approval. [Physical testing procedure](../SAFETY_PROTOCOL.md) |
| After capture | Data owner with Person A and Person B | Inspect rosbag metadata for topics, counts, rates, gaps and timing. Record MCAP relative path, bytes, SHA-256, private retention location and keep/exclude rationale. Preserve aborts and missing evidence explicitly. If a trajectory was split over multiple bag files, resolve it as one trajectory before using the single-MCAP converter. |
| Before fitting | Person A and evaluator | Construct the conversion row `trajectory_id,group_id,bag,instruction` with the verified single MCAP and exact recorded text. Preserve original team index metadata and group association. Confirm that only `expert_velocity` feeds the action labels and score each held-out trajectory separately. [Conversion and training protocol](README.md) |

The generator supports physical collection **only after specific approval and confirmed physical supervision**. Even the generated recording command is a future operator action. It does not start drivers, publish instructions or activate a controller. Capture approval must cover the selected topics, experiment, robot, limits and operator. Retain the immutable proposed plan beside the separately completed record, following the recovery manifest's private retention procedure. No real demonstration was collected while testing this tool.

```bash
python3 -m unittest discover -s code/demonstrations -p test_record_plan.py -v
```
