"""Convert single-trajectory ROS 2 MCAPs to supervised LeLaN velocity windows offline."""

import argparse
from bisect import bisect_left, bisect_right
import csv
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import re

# The released LeLaN loss integrates each of its 24 velocity pairs for 0.333 s.
HORIZON = 24
PERIOD_NS = 333_000_000


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_index(path):
    with path.open(newline="", encoding="utf-8-sig") as src:
        reader = csv.DictReader(src)
        if reader.fieldnames != ["trajectory_id", "group_id", "bag", "instruction"]:
            raise ValueError("expected trajectory_id,group_id,bag,instruction")
        rows = list(reader)
    ids, digests = set(), set()
    for row in rows:
        trajectory = row["trajectory_id"]
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", trajectory or "") or trajectory in ids:
            raise ValueError("invalid or duplicate trajectory ID")
        if None in row or not all(v and v.strip() for v in row.values()):
            raise ValueError("missing index field or extra CSV column")
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", row["group_id"]):
            raise ValueError("use a canonical group ID without whitespace")
        bag = path.parent / row["bag"]
        digest = file_hash(bag)
        if digest in digests:
            raise ValueError("same recording listed twice")
        ids.add(trajectory)
        digests.add(digest)
        row.update(bag=bag, bag_sha256=digest)
    return rows


def group_split(groups, seed):
    groups = sorted(set(groups), key=lambda g: hashlib.sha256((str(seed) + "\0" + g).encode()).digest())
    if len(groups) < 3:
        raise ValueError("at least three independent groups required for train/validation/test")
    holdout = max(1, round(0.15 * len(groups)))
    return {group: ("test" if i < holdout else "validation" if i < 2 * holdout else "train")
            for i, group in enumerate(groups)}


def read_messages(bag, topics, instruction):
    from mcap.reader import make_reader
    from mcap_ros2.decoder import DecoderFactory
    from PIL import Image

    names = dict(zip(topics, ["sensor_msgs/msg/CompressedImage", "geometry_msgs/msg/Twist", "std_msgs/msg/String"]))
    frames, stamps, actions = [], [], []
    prompt_start = None
    with bag.open("rb") as stream:
        reader = make_reader(stream, decoder_factories=[DecoderFactory()], validate_crcs=True)
        for schema, channel, record, msg in reader.iter_decoded_messages(topics=topics):
            kind = names[channel.topic]
            if schema is None or schema.name.replace("/msg/", "/") != kind.replace("/msg/", "/"):
                raise ValueError("wrong ROS type on " + channel.topic)
            ns = record.log_time
            if channel.topic == topics[2]:
                if msg.data.strip() != instruction.strip():
                    raise ValueError("recorded instruction differs from trajectory index")
                if prompt_start is None:
                    prompt_start = ns
            elif channel.topic == topics[1]:
                pair = [msg.linear.x, msg.angular.z]
                if not all(math.isfinite(v) for v in pair) or any(
                    v != 0 for v in (msg.linear.y, msg.linear.z, msg.angular.x, msg.angular.y)
                ):
                    raise ValueError("invalid planar velocity in " + bag.name)
                if stamps and ns <= stamps[-1]:
                    raise ValueError("ambiguous action timestamps")
                stamps.append(ns)
                actions.append(pair)
            else:
                payload = bytes(msg.data)
                with Image.open(BytesIO(payload)) as image:
                    if image.format != "JPEG" or image.mode != "RGB":
                        raise ValueError("expected a JPEG color observation")
                    image.load()
                if frames and ns <= frames[-1][0]:
                    raise ValueError("ambiguous camera timestamps")
                frames.append((ns, payload))
    if not frames or not actions or prompt_start is None:
        raise ValueError("trajectory missing RGB, actions or confirmed instruction")
    return frames, stamps, actions, prompt_start


def label_segments(stamps, instruction_ns, age_ns):
    """List the inclusive ends of continuous post-instruction command segments."""
    ends = []
    for i, stamp in enumerate(stamps):
        if stamp < instruction_ns:
            continue
        if i + 1 == len(stamps) or stamps[i + 1] - stamp > age_ns:
            ends.append(stamp)
    return ends


def observed_prefix(frame_ns, stamps, actions, instruction_ns, age_ns, segment_ends):
    # A missing packet may fall between two grid points, both of which have fresh labels.
    # Checking every raw command interval prevents bridging such a gap.
    first = bisect_right(stamps, frame_ns) - 1
    if first < 0:
        return [], []
    if segment_ends is None:
        # Original v1 samples at grid points and requires the entire horizon.
        last_ns = stamps[-1]
    else:
        if stamps[first] < instruction_ns:
            return [], []
        last_ns = segment_ends[bisect_left(segment_ends, stamps[first])]
    targets, source_ns = [], []
    for step in range(HORIZON):
        sample_ns = frame_ns + step * PERIOD_NS
        if sample_ns > last_ns:
            break
        i = bisect_right(stamps, sample_ns) - 1
        if sample_ns - stamps[i] > age_ns:
            break
        targets.append(actions[i])
        source_ns.append(stamps[i])
    return targets, source_ns


def validate_format(manifest):
    version = manifest['format_version']
    if (type(version) is not int or version not in (1, 2) or
            (manifest['horizon'], manifest['period_ns']) != (HORIZON, PERIOD_NS)):
        raise ValueError('incompatible demonstration format')
    if version == 2 and manifest.get('label_mode') != 'observed_prefix':
        raise ValueError('unsupported demonstration label mode')


def validate_window(row, manifest):
    """Check horizon length and stored label alignment before tensor conversion."""
    n = len(row['actions'])
    if manifest['format_version'] == 1:
        if n != HORIZON:
            raise ValueError('expected complete v1 action horizon')
        return
    times = row.get('action_source_ns')
    if not 1 <= n <= HORIZON or not isinstance(times, list) or len(times) != n:
        raise ValueError('invalid observed action prefix')
    frame_ns = row['stamp_ns']
    if type(frame_ns) is not int or frame_ns < 0:
        raise ValueError('invalid observation timestamp')
    age_ns = int(manifest['max_action_age_ms'] * 1e6)
    previous = None
    for step, source in enumerate(times):
        grid = frame_ns + step * PERIOD_NS
        if (type(source) is not int or source < 0 or not 0 <= grid - source <= age_ns or
                (previous is not None and source < previous)):
            raise ValueError('invalid observed action source timestamp')
        previous = source


def convert(row, directory, topics, age_ns, masked_tails=False):
    frames, stamps, actions, start = read_messages(row["bag"], topics, row["instruction"])
    directory.mkdir()
    used_hashes = set()
    windows = []
    segment_ends = label_segments(stamps, start, age_ns) if masked_tails else None
    for ns, payload in frames:
        if ns < start:
            continue
        targets, times = observed_prefix(ns, stamps, actions, start, age_ns, segment_ends)
        if not targets or (not masked_tails and len(targets) < HORIZON):
            continue
        filename = str(ns) + ".jpg"
        digest = hashlib.sha256(payload).hexdigest()
        used_hashes.add(digest)
        (directory / filename).write_bytes(payload)
        window = dict(frame=filename, frame_sha256=digest, stamp_ns=ns, actions=targets)
        if masked_tails:
            window['action_source_ns'] = times
        windows.append(window)
    if not windows:
        reason = 'no observed action prefixes' if masked_tails else 'no complete, fresh 24-action windows'
        raise ValueError(row['trajectory_id'] + ': ' + reason)
    (directory / "windows.json").write_text(json.dumps(windows) + "\n")
    return len(windows), len(frames), used_hashes


def prepare(index, out, topics, max_age_ms, seed, provenance, masked_tails=False):
    if not math.isfinite(max_age_ms) or max_age_ms <= 0 or len(set(topics)) != 3:
        raise ValueError("require a positive finite max age and three distinct topics")
    rows = read_index(index)
    splits = group_split((r["group_id"] for r in rows), seed)
    out.mkdir(parents=True, exist_ok=False)
    trajectories, owners = [], {}
    for row in rows:
        split = splits[row["group_id"]]
        count, total, hashes = convert(row, out / row["trajectory_id"], topics, int(max_age_ms * 1e6), masked_tails)
        for digest in hashes:
            if owners.setdefault(digest, split) != split:
                raise ValueError("identical RGB payload appears across splits")
        record = {k: row[k] for k in ("trajectory_id", "group_id", "bag_sha256", "instruction")}
        trajectories.append(dict(**record, split=split, frames=total, windows=count,
                                 windows_sha256=file_hash(out / row["trajectory_id"] / "windows.json")))
    result = dict(format_version=2 if masked_tails else 1, provenance=provenance, horizon=HORIZON, period_ns=PERIOD_NS,
                  clock="MCAP recorder log_time ns", topics=topics, max_action_age_ms=max_age_ms,
                  seed=seed, index_sha256=file_hash(index), trajectories=trajectories)
    if masked_tails:
        result['label_mode'] = 'observed_prefix'
    # Write the completion marker only after validating all trajectories. Failed directories
    # keep their evidence and cannot be accidentally reused by another conversion.
    with (out / "manifest.json").open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--rgb-topic", required=True)
    parser.add_argument("--action-topic", required=True)
    parser.add_argument("--instruction-topic", required=True)
    parser.add_argument("--max-action-age-ms", type=float, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--provenance", choices=("physical", "simulation", "synthetic"), required=True)
    parser.add_argument("--masked-tails", action="store_true", help="retain contiguous observed prefixes (v2); max-action-age also bounds inter-command gaps")
    args = parser.parse_args()
    try:
        prepare(args.index, args.out, [args.rgb_topic, args.action_topic, args.instruction_topic],
                args.max_action_age_ms, args.seed, args.provenance, args.masked_tails)
    except (ValueError, OSError, ImportError) as error:
        parser.exit(2, f"Conversion failed: {error}\n")
