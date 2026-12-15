"""COCO sample construction uses disjoint image IDs and existing labels."""
import unittest

from prepare_coco_cup import select


class SamplingTests(unittest.TestCase):
    def test_strata_and_negative_reserve_are_disjoint_and_order_invariant(self):
        names = {47: "cup", 44: "bottle", 46: "wine glass", 51: "bowl", 1: "person"}
        data = dict(categories=[dict(id=k, name=v) for k, v in names.items()], images=[], annotations=[])
        for i, cat in enumerate([47] * 62 + [44] * 140 + [1] * 40):
            data["images"].append(dict(id=i, file_name=f"{i}.jpg", width=5, height=5, license=4))
            data["annotations"].append(dict(image_id=i, category_id=cat, iscrowd=int(i == 0), bbox=[0, 0, 1, 1]))
        primary = select(data)
        reserve = select(data, negative_reserve=True)
        self.assertEqual(len(primary), 96)
        self.assertEqual(len(reserve), 96)
        self.assertTrue(all(not r["label"] and r["category"] == "lookalike" for r in reserve))
        self.assertEqual(len({r["image_id"] for r in primary + reserve}), 192)
        self.assertNotIn(0, {r["image_id"] for r in primary})
        data["images"].reverse()
        self.assertEqual(select(data), primary)
