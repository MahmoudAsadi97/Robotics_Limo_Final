"""Deterministic cross-clock, sample causality and shadow veto regression cases."""
import math
import unittest
from evaluate import CHECKPOINT, ENGINE, TEXT, evaluate

EPOCH = 1_790_000_000_000_000_000
CAM = 1_500_000_000
MS = 1_000_000
RGB = 'a' * 64


def row(source, receipt):
    step = math.radians(220 / 262)
    return dict(stamp_ns=EPOCH + source, receipt_ns=receipt, ros_now_ns=EPOCH+receipt+250,
                host_delivery_monotonic_ns=receipt+MS, frame_id='laser_link', angle_min=math.radians(-110),
                angle_max=math.radians(110), angle_increment=step, range_min=.03, range_max=12,
                ranges_m=[1.0] * 263)


def sample(t):
    return dict(mono_before_ns=t-500, realtime_ns=EPOCH+t, mono_after_ns=t+500)


def bundle():
    dq=CAM+65*MS
    return dict(camera=dict(experiment='EXP_SHADOW_014', mode='capture-approved', origin='v4l2_dequeue', rgb8_sha256=RGB, width=640,
                height=480, rgb_encoding='RGB8', rgb_bytes=921600, v4l2_flags=0x2000, timestamp_source='eof', timestamp_clock='monotonic',
                v4l2_timestamp_ns=CAM, receipt_monotonic_before_ns=dq-500, receipt_unix_ns=EPOCH+dq,
                receipt_monotonic_after_ns=dq+500), scan={'rows':[row(CAM-20*MS,CAM-10*MS),row(CAM+70*MS,CAM+75*MS)]},
                inference=dict(experiment='EXP_SHADOW_014', mode='capture-approved', prompt='chair', units=['m/s','rad/s'], actions=[[.25,.1]]*24, input_rgb_sha256=RGB,
                input_shape=[480,640,3], checkpoint_sha256=CHECKPOINT, engine_sha256=ENGINE, text_sha256=TEXT,
                policy_started_monotonic_ns=CAM+70*MS, policy_finished_monotonic_ns=CAM+110*MS),
                clock_samples=[sample(CAM-200*MS),sample(CAM+140*MS)], decision_monotonic_ns=CAM+140*MS)


class ShadowTests(unittest.TestCase):
    def test_source_and_receipt_alignment_are_distinct(self):
        r=evaluate(**bundle())
        self.assertEqual(r['nearest_source_pair']['row_index'],0)
        self.assertEqual(r['nearest_receipt_pair']['row_index'],1)
        self.assertEqual(r['clock_bridge']['observed_half_width_ns'],500)
        self.assertTrue(r['source_pair_within_limit'] and r['numeric_time_checks_passed'])
        self.assertTrue(r['policy']['frame_bound_policy_valid'])
        self.assertEqual(r['policy']['policy_observation_source_monotonic_ns'],CAM)
        self.assertEqual(r['action']['requested_action_sector']['reason'],'turn_sweep_unobserved')
        self.assertEqual(r['action']['straight_front_sector']['nearest_valid_range_m'],1.)
        for k in ('target_unverified','emergency_stop_state_unknown','drive_source_authority_unverified'):
            self.assertIn(k,r['vetoes'])
        self.assertEqual((r['report_decision'],r['evaluated_m_s'],r['publications']),('stop',0.,0))

    def test_paired_frame_and_recent_output_can_still_use_stale_inputs(self):
        b=bundle();b['decision_monotonic_ns']=CAM+800*MS;b['inference']['policy_finished_monotonic_ns']=CAM+799*MS
        r=evaluate(**b); self.assertTrue(r['source_pair_within_limit']); self.assertFalse(r['numeric_time_checks_passed'])
        self.assertTrue(r['policy']['output_fresh_at_decision']); self.assertFalse(r['policy']['input_fresh_at_decision'])
        self.assertIn('camera_observation_stale_or_future',r['vetoes'])

    def test_causal_arrival_and_latest_result(self):
        b=bundle(); b['scan']['rows'][0]['host_delivery_monotonic_ns']=b['decision_monotonic_ns']+1
        r=evaluate(**b); self.assertEqual(r['after_decision_rows'],1);self.assertEqual(r['nearest_source_pair']['row_index'],1)
        self.assertFalse(r['source_pair_within_limit']);b['inference']['policy_finished_monotonic_ns']=b['decision_monotonic_ns']+1
        self.assertFalse(evaluate(**b)['policy']['frame_bound_policy_valid'])

    def test_clock_unknown_or_jumped(self):
        b=bundle(); b['camera']['timestamp_clock']='unknown'; r=evaluate(**b)
        self.assertIsNone(r['nearest_source_pair']); self.assertIsNotNone(r['nearest_receipt_pair'])
        b=bundle();b['clock_samples'][1]['realtime_ns']+=2_000*MS;r=evaluate(**b)
        self.assertIsNone(r['nearest_source_pair']);self.assertIn('clock_bridge_uncertain',r['vetoes'])

    def test_malformed_scan_clock_bad_hash_and_actor_identity(self):
        b=bundle();b['scan']['rows'][0]['ros_now_ns']+=1000*MS;b['inference']['input_rgb_sha256']='b'*64
        r=evaluate(**b);self.assertEqual(r['rejected_scan_rows'],1);self.assertFalse(r['policy']['frame_bound_policy_valid'])
        self.assertIsNone(r['policy']['policy_observation_source_monotonic_ns']);b=bundle()
        b['camera'].update(mode='fixture',origin='generated_fixture');r=evaluate(**b)
        self.assertFalse(r['physical_camera_origin']); self.assertFalse(r['policy']['frame_bound_policy_valid'])


if __name__ == '__main__':
    unittest.main()
