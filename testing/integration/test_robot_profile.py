"""Synthetic school profiles. No ROS, Docker or device access."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import robot_profile as rp


class ProfileTests(unittest.TestCase):
    def identify(self, digits='003520', domain='14', **changes):
        settings = dict(LIMO_NAMESPACE='limo_pro_'+str(int(digits)),
                        LIMO_BASE_PORT='ttyTHS0', ROS_DOMAIN_ID='42')
        settings.update(changes)
        return rp.identify('limo'+digits, dict(ROBOT_NAME='LM-'+digits, ROS_DOMAIN_ID=domain), settings)

    def test_known_units(self):
        self.assertEqual(self.identify()['launcher_modes'], ['hallway'])
        self.assertEqual(self.identify('003367','16')['launcher_modes'], ['course'])

    def test_missing_commissioning_blocks_live(self):
        unit = self.identify()
        with patch.object(rp, 'COMMISSIONING', {}), patch.object(rp, 'local', return_value=unit):
            self.assertIsNone(rp.commissioning(unit))
            with self.assertRaisesRegex(ValueError, 'commissioning'):
                rp.require('live')

    def test_serial_checks_reject_missing_or_conflicting_drivers(self):
        import sensor_tf
        unit = self.identify()['label']
        config = sensor_tf.profile(unit)
        lines = ['driver Serial: '+config['lidar_serial']]
        self.assertEqual(len(sensor_tf.serial_issues(unit,lines)),1)
        lines.append('camera Serial number: '+config['camera_serial'])
        self.assertEqual(sensor_tf.serial_issues(unit,lines),[])
        lines.append('driver Serial: unrelated')
        self.assertIn('lidar',sensor_tf.serial_issues(unit,lines)[0])

    def test_live_rejects_mismatched_mount_digest(self):
        import sensor_tf
        import os
        with patch.dict(os.environ, dict(ROS_DOMAIN_ID='93',LIMO_LIVE_OBSERVATIONS='enabled',
                                         LIMO_EXPORT_MODE='live',LIMO_MOUNT_DIGEST='unverified')):
            with self.assertRaisesRegex(RuntimeError,'mount calibration'):
                sensor_tf.verify_mount_mode(sensor_tf.profile(self.identify()['label']))

    def test_unknown_unit_inventory_only(self):
        unit = self.identify('009999','13')
        self.assertEqual(unit['launcher_modes'], [])
        with patch.object(rp,'local',return_value=unit):
            for mode in ('hallway','course'):
                with self.assertRaises(ValueError):
                    rp.require(mode)

    def test_mismatch(self):
        for kwargs in [dict(domain='16'),dict(LIMO_NAMESPACE='limo_pro_3367'),
                       dict(LIMO_BASE_PORT='ttyUSB0'),dict(ROS_DOMAIN_ID='93')]:
            with self.assertRaises(ValueError):
                self.identify(**kwargs)

    def test_config_data_only(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root)/'robot.env'
            p.write_text('IGNORED=abc\nLIMO_NAMESPACE="limo_pro_3520"\n')
            self.assertEqual(rp.read_fields(p,{'LIMO_NAMESPACE'}),dict(LIMO_NAMESPACE='limo_pro_3520'))
            p.write_text('ROS_DOMAIN_ID=14\nROS_DOMAIN_ID=16\n')
            with self.assertRaises(ValueError):
                rp.read_fields(p,{'ROS_DOMAIN_ID'})

    def test_offline_images(self):
        with patch.object(rp.subprocess,'check_output',return_value=rp.IMAGES['first']):
            self.assertEqual(rp.offline_image(),rp.IMAGES['first'])
        with patch.object(rp.subprocess,'check_output',return_value='other'):
            with self.assertRaises(ValueError):
                rp.offline_image()
