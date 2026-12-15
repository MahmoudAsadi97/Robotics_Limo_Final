"""Small synthetic CDR bags exercise conversion. They are never physical demonstrations."""
import csv
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest

from prepare import (group_split, label_segments, observed_prefix, prepare, validate_format,
                     validate_window, PERIOD_NS, HORIZON)
try:
    from mcap_ros2.writer import Writer
    from PIL import Image
except ImportError:
    Writer = None

TOPICS = ("/rgb", "/action", "/instruction")
IMAGE = """std_msgs/Header header
string format
uint8[] data
================================================================================
MSG: std_msgs/Header
builtin_interfaces/Time stamp
string frame_id
================================================================================
MSG: builtin_interfaces/Time
int32 sec
uint32 nanosec"""
TWIST = """geometry_msgs/Vector3 linear
geometry_msgs/Vector3 angular
================================================================================
MSG: geometry_msgs/Vector3
float64 x
float64 y
float64 z"""


def write_fixture(path, color, prompt, last_step=24, stop_from=None, commands_per_step=1):
    jpeg = BytesIO()
    Image.new("RGB", (4, 4), color).save(jpeg, format="JPEG")
    t0 = 1_000_000_000
    with path.open("wb") as stream:
        writer = Writer(stream)
        text = writer.register_msgdef("std_msgs/msg/String", "string data")
        twist = writer.register_msgdef("geometry_msgs/msg/Twist", TWIST)
        image = writer.register_msgdef("sensor_msgs/msg/CompressedImage", IMAGE)
        writer.write_message(TOPICS[2], text, {"data": prompt}, log_time=t0)
        for i in range(last_step):
            t = t0 + PERIOD_NS * i
            stopping = stop_from is not None and i >= stop_from
            vx, wz = (0.0, 0.0) if stopping else (i / 100.0, -0.1)
            n = commands_per_step if i < last_step - 1 else 1
            for j in range(n):
                writer.write_message(TOPICS[1], twist, {"linear": {"x": vx}, "angular": {"z": wz}},
                                     log_time=t + j * PERIOD_NS // commands_per_step)
            writer.write_message(TOPICS[0], image, {"data": jpeg.getvalue(), "format": "jpeg"}, log_time=t)
        writer.finish()


@unittest.skipUnless(Writer, "requires mcap-ros2-support and Pillow")
class PreparationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.index = self.root / "index.csv"
        self.output = self.root / "dataset"
        with self.index.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("trajectory_id", "group_id", "bag", "instruction"))
            for i, color in enumerate(("red", "green", "blue", "white")):
                bag = self.root / (str(i) + ".mcap")
                write_fixture(bag, color, "Approach the cup.")
                writer.writerow((f"traj{i}", f"group{i % 3}", bag.name, "Approach the cup."))

    def convert(self):
        return prepare(self.index, self.output, TOPICS, 100, 42, "synthetic")

    def test_alignment_and_trajectory_integrity(self):
        record = self.convert()
        self.assertEqual(len(record["trajectories"]), 4)
        self.assertEqual(record["provenance"], "synthetic")
        rows = record["trajectories"]
        self.assertEqual(rows[0]["split"], rows[3]["split"])
        self.assertEqual({r["split"] for r in rows}, {"train", "validation", "test"})
        windows = json.loads((self.output / "traj0/windows.json").read_text())
        self.assertEqual(len(windows), 1)
        self.assertEqual(len(windows[0]["actions"]), HORIZON)
        self.assertEqual(windows[0]["actions"][-1], [0.23, -0.1])
        with self.assertRaises(FileExistsError):
            self.convert()

    def test_no_padding_after_short_recording(self):
        write_fixture(self.root / "0.mcap", "red", "Approach the cup.", 22)
        with self.assertRaisesRegex(ValueError, "no complete"):
            self.convert()
        self.assertFalse((self.output / "manifest.json").exists())

    def test_short_trial_keeps_observed_terminal_stop(self):
        write_fixture(self.root / "0.mcap", "red", "Approach the cup.", 4, stop_from=2, commands_per_step=4)
        record = prepare(self.index, self.output, TOPICS, 100, 42, "synthetic", masked_tails=True)
        self.assertEqual((record['format_version'], record['label_mode']), (2, 'observed_prefix'))
        windows = json.loads((self.output / "traj0/windows.json").read_text())
        self.assertEqual([len(r['actions']) for r in windows], [4, 3, 2, 1])
        self.assertEqual(windows[-1]['actions'], [[0.0, 0.0]])
        self.assertEqual(windows[-1]['action_source_ns'], [windows[-1]['stamp_ns']])
        self.assertEqual(sum(r['actions'][0] == [0, 0] for r in windows), 2)
        for row in windows:
            validate_window(row, record)

    def test_refuse_mismatched_instruction(self):
        write_fixture(self.root / "0.mcap", "red", "Approach the bottle.")
        with self.assertRaisesRegex(ValueError, "instruction differs"):
            self.convert()

    def test_reject_duplicate_recording(self):
        (self.root / "0.mcap").write_bytes((self.root / "1.mcap").read_bytes())
        with self.assertRaisesRegex(ValueError, "recording listed twice"):
            self.convert()

    def test_reject_duplicate_observation_across_splits(self):
        write_fixture(self.root / "0.mcap", "blue", "  Approach the cup.")
        with self.assertRaisesRegex(ValueError, "RGB payload appears across splits"):
            self.convert()

    def test_group_whitespace_cannot_split_a_layout(self):
        self.index.write_text(self.index.read_text().replace("group0", "group0 ", 1))
        with self.assertRaisesRegex(ValueError, "canonical group"):
            self.convert()

    def test_reject_checkpoint_scored_on_changed_split(self):
        from evaluate_actions import check_training_record
        record = self.root / "training.json"
        record.write_text(json.dumps(dict(manifest_sha256="v1", checkpoint_sha256="ck",
                                          provenance="synthetic")))
        check_training_record(record, "v1", "ck", "synthetic")
        with self.assertRaisesRegex(ValueError, "training record"):
            check_training_record(record, "different_split", "ck", "synthetic")

    def test_group_assignment_is_independent_of_row_order(self):
        self.assertEqual(group_split(list("abcdef"), 4), group_split(list("fedcba"), 4))
        with self.assertRaises(ValueError):
            group_split(["g", "g"], 42)


class ObservedPrefixTests(unittest.TestCase):
    def test_no_bridge_over_mid_grid_gap_and_no_pre_prompt_or_post_end_extrapolation(self):
        p = PERIOD_NS
        # Commands at both grid ticks are fresh, but the gap between them exceeds 100 ms.
        stamps = [p, p + 10, 2*p, 2*p + 50000000]
        acts = [[0.1, 0.2], [0.2, 0.3], [0., 0.], [0., 0.]]
        age = 100000000
        ends = label_segments(stamps, p, age)
        self.assertEqual(observed_prefix(p, stamps, acts, p, age, ends), ([acts[0]], [p]))
        self.assertEqual(observed_prefix(p+11, stamps, acts, p, age, ends), ([], []))
        self.assertEqual(observed_prefix(stamps[-1]+1, stamps, acts, p, age, ends), ([], []))
        self.assertEqual(observed_prefix(2*p, stamps, acts, p, age, ends), ([acts[2]], [2*p]))
        after_instruction = label_segments(stamps, p+20, age)
        self.assertEqual(observed_prefix(p+21, stamps, acts, p+20, age, after_instruction), ([], []))

    def test_format_v1_and_v2_require_consistent_horizons_and_stamps(self):
        v1 = dict(format_version=1, horizon=24, period_ns=PERIOD_NS)
        v2 = dict(v1, format_version=2, label_mode='observed_prefix', max_action_age_ms=100)
        validate_format(v1)
        validate_format(v2)
        with self.assertRaises(ValueError):
            validate_format(dict(v2, format_version=7))
        validate_window({'actions': [[0., 0.]]*24}, v1)
        with self.assertRaises(ValueError):
            validate_window({'actions': [[0., 0.]]}, v1)
        row = dict(stamp_ns=1000000000, actions=[[0., 0.]], action_source_ns=[1000000000])
        validate_window(row, v2)
        for stamps in ([], [1000000001], [800000000], [True]):
            with self.assertRaises(ValueError):
                validate_window(dict(row, action_source_ns=stamps), v2)
