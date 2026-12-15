import json
import math
from pathlib import Path
import unittest

from replay_gate import Limits, ReplayGate, select_target


LIMITS = Limits(**json.loads((Path(__file__).resolve().parents[2] /
                              'PROJECT_RECOVERY/config/safety.example.json').read_text()))


def example():
    stamp = 10**12
    scan = dict(frame_id='laser_link', range_min=0.03, range_max=12, stamp_ns=stamp,
                angle_min=-math.pi, angle_max=math.pi, angle_increment=math.pi / 180,
                ranges_m=[2.0] * 361)
    return dict(now_ns=stamp, camera_ns=stamp, policy_ns=stamp, scan=scan, prompt='Approach the cup.',
                candidates=[{'name': 'cup'}], actions=[[0.05, 0.1] for _ in range(24)],
                exclusive_source=True, emergency_stop=False)


class ReplayTests(unittest.TestCase):
    def test_instruction_and_uniqueness(self):
        options = [dict(name='cup', color='red', side='left'), dict(name='cup', color='blue', side='right')]
        for text, expected in [('cup', 'target_ambiguous'), ('Navigate to the red cup.', 'target_unique'),
                               ('Move toward the object on the left.', 'target_unique'),
                               ('bring me coffee', 'unsupported_instruction'), ('chair', 'target_missing'),
                               ('approach the green cup', 'unsupported_instruction')]:
            with self.subTest(text=text):
                self.assertEqual(select_target(text, options), expected)
        self.assertEqual(select_target('red cup', [{'name': 'cup'}]), 'target_unverified')
        self.assertEqual(select_target('cup', None), 'target_unverified')

    def test_recorded_instruction_requires_forward_target_and_arrival_evidence(self):
        for name in ('bottle', 'cup', 'backpack', 'laptop', 'chair'):
            with self.subTest(name=name):
                case = example()
                case['prompt'] = 'Go to the {} in front and stop.'.format(name)
                candidate = {'name': name}
                case['candidates'] = [candidate]
                self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'target_unverified')
                candidate['in_front'] = False
                self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'target_missing')
                candidate['in_front'] = True
                self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'arrival_unverified')
                case['target_reached'] = False
                gate = ReplayGate(LIMITS)
                self.assertEqual(gate.evaluate(**case)['decision'], 'pass')
                case['target_reached'] = True
                self.assertEqual(gate.evaluate(**case)['reason'], 'target_reached')
                case['target_reached'] = False
                self.assertEqual(gate.evaluate(**case)['reason'], 'target_reached')

    def test_actuation_bounds_and_slowdown(self):
        case = example()
        case['actions'][0] = [3., -2.]
        gate = ReplayGate(LIMITS)
        row = gate.evaluate(**case)
        self.assertEqual((row['reason'], row['evaluated_m_s'], row['evaluated_rad_s']), ('speed_cap', 0.1, -0.3))
        case['scan']['ranges_m'][180] = LIMITS.slow_range_m
        row = gate.evaluate(**case)
        self.assertEqual(row['reason'], 'lidar_slow')
        self.assertAlmostEqual(row['evaluated_m_s'], 0.04)
        self.assertAlmostEqual(row['evaluated_rad_s'], -0.12)

    def test_close_point_overrides_policy_and_latches(self):
        case = example()
        case['scan']['ranges_m'][180] = LIMITS.stop_range_m
        gate = ReplayGate(LIMITS)
        row = gate.evaluate(**case)
        self.assertEqual(row['reason'], 'lidar_stop')
        self.assertEqual((row['evaluated_m_s'], row['evaluated_rad_s']), (0., 0.))
        self.assertEqual(gate.evaluate(**example()), row)
        self.assertEqual(ReplayGate(LIMITS).evaluate(**example())['decision'], 'pass')

    def test_blind_sector_front_and_turn(self):
        case = example()
        case['scan']['ranges_m'][173:187] = [None] * 14
        self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'turn_sweep_unobserved')
        case['actions'][0] = [0.05, 0.0]
        self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'front_unobserved')
        case['scan']['ranges_m'] = [float('inf')] * 361
        self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['decision'], 'stop')
        case = example()
        case['scan']['ranges_m'][:60] = [None] * 60
        self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'turn_sweep_unobserved')
        case['actions'][0][1] = 0.0
        self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['decision'], 'pass')

    def test_malformed_action_or_scan(self):
        for change in (None, [], [[1., 0.]] * 23, [[0., float('nan')]] * 24,
                       [[True, 0.]] * 24, [[0., 1.]] * 23 + [['bad', 0.]]):
            case = example()
            case['actions'] = change
            self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'invalid_policy_horizon')
        case = example()
        case['actions'][0][0] = -0.01
        self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'reverse_unsupported')
        for key, value in [('range_min', None), ('range_max', 0.25), ('angle_max', 0),
                           ('angle_increment', float('nan')), ('ranges_m', [])]:
            case = example()
            case['scan'][key] = value
            self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'invalid_scan')

    def test_time_and_source_faults(self):
        for key, value, reason in [('camera_ns', 1, 'camera_missing_stale_or_future'),
                                   ('policy_ns', None, 'policy_missing_stale_or_future'),
                                   ('policy_ns', 10**12+1, 'policy_missing_stale_or_future'),
                                   ('policy_ns', 10**12-1, 'policy_observation_mismatch'),
                                   ('exclusive_source', False, 'source_conflict_or_unknown'),
                                   ('emergency_stop', True, 'emergency_stop_or_unknown'),
                                   ('now_ns', None, 'invalid_clock')]:
            with self.subTest(key=key, value=value):
                case = example()
                case[key] = value
                self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], reason)
        case = example()
        case['scan']['stamp_ns'] -= 100000000
        self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'sensor_skew')
        case['scan']['stamp_ns'] -= 200000000
        self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'scan_missing_stale_or_future')
        case['scan'] = None
        self.assertEqual(ReplayGate(LIMITS).evaluate(**case)['reason'], 'scan_missing_stale_or_future')


if __name__ == '__main__':
    unittest.main()
