"""Small regressions for threshold selection and image-based scoring."""
import unittest

from cup_presence import freeze, iou, metrics, summarize, window_starts


class PresenceTests(unittest.TestCase):
    def row(self, digest, split, label, score, overlap):
        det = dict(score=score, max_box_iou=overlap)
        return dict(image_sha256=digest, split=split, label=label, full=det, full_and_tiles=det)

    def test_threshold_calibrated_with_no_false_positives_ties_towards_higher_threshold(self):
        rows = [self.row("pos", "calibration", True, 0.41, 0.7),
                self.row("neg", "calibration", False, 0.31, 0.0)]
        self.assertEqual(freeze(rows, "full"), 0.4)
        metrics_at_threshold = metrics(rows, "full", 0.4)
        self.assertEqual(metrics_at_threshold["tp"], 1)
        self.assertEqual(metrics_at_threshold["localized_admitted_positives"], 1)

    def test_evaluation_labels_do_not_change_thresholds_and_duplicate_images_fail(self):
        rows = [self.row("1", "calibration", True, 0.62, 0.1),
                self.row("2", "calibration", False, 0.5, 0.0),
                self.row("3", "evaluation", False, 0.99, 0.0),
                self.row("4", "robot", True, 0.01, None)]
        result = summarize(rows)
        self.assertEqual(result["thresholds"]["full"], 0.6)
        self.assertEqual(result["metrics"]["evaluation"]["full"]["selected"]["fp"], 1)
        with self.assertRaises(ValueError):
            summarize(rows + [rows[-1]])

    def test_window_boundaries_and_spatial_overlap(self):
        self.assertEqual(window_starts(317), [0])
        self.assertEqual(window_starts(641), [0, 160, 320, 321])
        self.assertEqual(iou([110, 50, 140, 80], [110, 50, 30, 30]), 1.0)
        self.assertEqual(iou([0, 0, 30, 30], [110, 50, 30, 30]), 0.0)
