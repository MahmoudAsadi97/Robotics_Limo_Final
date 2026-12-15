"""Print an offline recording plan for one proposed LIMO demonstration. Never starts ROS."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shlex


# prepare.py consumes JPEG CompressedImage, an unstamped expert Twist and text.
REQUIRED_TYPES = {
    'rgb': ('sensor_msgs/msg/CompressedImage',),
    'instruction': ('std_msgs/msg/String',),
    'expert_velocity': ('geometry_msgs/msg/Twist',),
    'guarded_velocity': ('geometry_msgs/msg/Twist', 'geometry_msgs/msg/TwistStamped'),
    'odometry': ('nav_msgs/msg/Odometry',),
    'scan': ('sensor_msgs/msg/LaserScan',),
}
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]*')
ROS_NAME = re.compile(r'(?:/[A-Za-z_][A-Za-z0-9_]*)+')
ROS_TYPE = re.compile(r'[a-z][a-z0-9_]*/msg/[A-Z][A-Za-z0-9]*')


def template():
    return dict(experiment_id=None, trajectory_id=None, group_id=None, instruction=None,
                output_parent=None, topics={role: dict(name=None, type=types[0])
                                           for role, types in REQUIRED_TYPES.items()},
                extra_topics=[])


def build_plan(config):
    if not isinstance(config, dict) or set(config) != set(template()):
        raise ValueError('Use the field names in --template')
    for key in ('experiment_id', 'trajectory_id', 'group_id'):
        value = config[key]
        if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
            raise ValueError('Invalid ' + key)
    for key in ('instruction', 'output_parent'):
        value = config[key]
        if not isinstance(value, str) or not value.strip() or value != value.strip() or not value.isprintable():
            raise ValueError('Provide a nonempty single-line ' + key)
    parent = PurePosixPath(config['output_parent'])
    if not parent.is_absolute() or '..' in parent.parts:
        raise ValueError('output_parent must be an absolute target-robot path without parent traversal')
    topics = config['topics']
    if not isinstance(topics, dict) or set(topics) != set(REQUIRED_TYPES):
        raise ValueError('Specify all six topic roles; use extra_topics for optional streams')
    extra = config['extra_topics']
    if not isinstance(extra, list):
        raise ValueError('extra_topics must be a list of name/type pairs')
    selected = [(role, topics[role]) for role in REQUIRED_TYPES]
    selected.extend(('extra', spec) for spec in extra)
    names = []
    for role, spec in selected:
        if not isinstance(spec, dict) or set(spec) != {'name', 'type'}:
            raise ValueError('Specify a name/type pair for ' + role)
        name, typ = spec['name'], spec['type']
        if not isinstance(name, str) or not ROS_NAME.fullmatch(name) or '__' in name:
            raise ValueError('Expected a fully qualified ROS topic for ' + role)
        if not isinstance(typ, str) or not ROS_TYPE.fullmatch(typ):
            raise ValueError('Invalid ROS message type for ' + role)
        if role in REQUIRED_TYPES and typ not in REQUIRED_TYPES[role]:
            raise ValueError('Incompatible message type for ' + role)
        if name in names:
            raise ValueError('Topic roles must be distinct, including expert and guarded velocity')
        names.append(name)
    target = str(parent / config['trajectory_id'])
    argv = ['ros2', 'bag', 'record', '-s', 'mcap', '-o', target, '--topics', *names]
    canonical = json.dumps(config, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    # Null entries describe information to establish before/during/after an approved collection.
    return dict(format_version=1, status='AWAITING_HARDWARE_TEST_APPROVAL', config_sha256=digest,
                proposed=json.loads(canonical), bag_directory=target, record_argv=argv, quoted_record_command=shlex.join(argv),
                collection_record=dict(
                    approval_reference=None, operator=None, present_supervisor=None, ros_owner=None,
                    robot_id=None, steering_mode=None, ros_domain_id=None,
                    verified_topic_graph=None, runtime_versions=None,
                    course_layout=None, target_instance=None, distractors=None, lighting=None,
                    start_pose=None, agreed_arrival_definition=None, approved_limits=None,
                    actual_start_utc=None, actual_end_utc=None, stop_reason=None,
                    outcome=None, safety_event_log=None, topic_counts_rates_gaps=None, timing_review=None,
                    mcap_relative_path=None, mcap_bytes=None, mcap_sha256=None, retention_location=None,
                    training_disposition=None))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--config', type=Path, help='local JSON plan configuration')
    mode.add_argument('--template', action='store_true', help='print a blank JSON configuration')
    args = parser.parse_args()
    try:
        plan = template() if args.template else build_plan(json.loads(args.config.read_text()))
        print(json.dumps(plan, indent=2, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError) as error:
        parser.exit(2, 'Recording plan failed: {}\n'.format(error))
