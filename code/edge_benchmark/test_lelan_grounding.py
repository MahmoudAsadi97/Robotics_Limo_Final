"""Scientific pairing rules for the closed archive-label experiment."""
import unittest

from lelan_grounding import PROMPTS, analyze


def observations():
    rows = []
    for mirrored in (True, False):
        for variant in PROMPTS:
            for repeat in (1, 2):
                rows.append(dict(scene="left-cup", archive_cup_label="left", image_sha256="rgb",
                                 labels_sha256="labels", prompt=variant, variant=variant,
                                 mirrored=mirrored, repeat=repeat, actions=[[0.1, 0.05]] * 24,
                                 requested_target_label=None if variant == "bottle_control" else
                                 ("right" if mirrored else "left")))
    return rows


class GroundingTests(unittest.TestCase):
    def test_only_annotated_targets_are_scored_and_mirrors_are_paired(self):
        result = analyze(observations())
        self.assertEqual(result["unique_frames"], 1)
        self.assertEqual(len(result["annotated_cup_scores"]), 4)
        self.assertEqual(sum(r["correct"] for r in result["annotated_cup_scores"]), 2)
        self.assertEqual(result["repeat_max_abs_horizon_delta"], [0, 0])
        self.assertEqual(result["prompt_changes"]["bottle_control"]["paired_views"], 2)

    def test_corrupted_pairs_and_invented_absence_rejected(self):
        for corrupt in ("source", "label", "incomplete"):
            with self.subTest(corrupt=corrupt):
                rows = observations()
                if corrupt == "source":
                    rows[0]["image_sha256"] = "changed"
                elif corrupt == "label":
                    next(r for r in rows if r["variant"] == "bottle_control")["requested_target_label"] = "absent"
                else:
                    rows.pop()
                with self.assertRaises(ValueError):
                    analyze(rows)
