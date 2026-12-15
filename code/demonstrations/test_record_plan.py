"""Synthetic offline configuration tests; no ROS, recorder, or physical samples."""

import shlex
import tempfile
from pathlib import Path
import unittest

from record_plan import build_plan, template


def example():
    config = template()
    config.update(experiment_id='EXP_SYNTHETIC', trajectory_id='demo-01', group_id='layout-A',
                  instruction='Approach the cup.', output_parent="/test/output with space/operator's copy")
    for role, topic in config['topics'].items():
        topic['name'] = '/fixture/' + role
    return config


class RecordPlanTests(unittest.TestCase):
    def test_explicit_mcap_arguments_roundtrip_without_starting_recorder(self):
        config = example()
        config['extra_topics'].append(dict(name='/fixture/transforms', type='tf2_msgs/msg/TFMessage'))
        with tempfile.TemporaryDirectory() as root:
            config['output_parent'] = str(Path(root) / "nonexistent/operator's copy")
            plan = build_plan(config)
            self.assertEqual(list(Path(root).iterdir()), [])
        argv = shlex.split(plan['quoted_record_command'])
        self.assertEqual(argv, plan['record_argv'])
        self.assertEqual(argv[:8], ['ros2', 'bag', 'record', '-s', 'mcap', '-o',
                                    str(Path(config['output_parent']) / 'demo-01'), '--topics'])
        self.assertEqual(set(argv[8:]), {x['name'] for x in config['topics'].values()} | {'/fixture/transforms'})
        self.assertEqual(plan['status'], 'AWAITING_HARDWARE_TEST_APPROVAL')
        self.assertTrue(all(v is None for v in plan['collection_record'].values()))

    def test_distinct_compatible_expert_labels(self):
        config = example()
        config['topics']['expert_velocity']['name'] = config['topics']['guarded_velocity']['name']
        with self.assertRaisesRegex(ValueError, 'distinct'):
            build_plan(config)
        config = example()
        config['topics']['expert_velocity']['type'] = 'geometry_msgs/msg/TwistStamped'
        with self.assertRaisesRegex(ValueError, 'expert_velocity'):
            build_plan(config)
        config = example()
        config['topics']['guarded_velocity']['type'] = 'geometry_msgs/msg/TwistStamped'
        build_plan(config)
        del config['topics']['instruction']
        with self.assertRaisesRegex(ValueError, 'six topic roles'):
            build_plan(config)

    def test_unset_inputs_and_invalid_topic_paths(self):
        with self.assertRaises(ValueError):
            build_plan(template())
        for name in ('--all', '/fixture/../guarded', '/fixture/tw ist', 'cmd_vel'):
            config = example()
            config['topics']['expert_velocity']['name'] = name
            with self.assertRaisesRegex(ValueError, 'fully qualified'):
                build_plan(config)
        config = example()
        config['trajectory_id'] = '../other'
        with self.assertRaisesRegex(ValueError, 'trajectory_id'):
            build_plan(config)

    def test_record_command_never_contains_prompt_and_changes_are_traceable(self):
        cfg = example()
        before = build_plan(cfg)
        cfg['instruction'] = 'Navigate to the red bottle.'
        after = build_plan(cfg)
        self.assertNotEqual(before['config_sha256'], after['config_sha256'])
        self.assertEqual(before['record_argv'], after['record_argv'])
        self.assertNotIn(cfg['instruction'], after['quoted_record_command'])


if __name__ == '__main__':
    unittest.main()
