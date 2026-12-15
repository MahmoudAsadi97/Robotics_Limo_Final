"""Reproduce the offline instruction and horizontal-mirroring experiment on archived RGB and cup labels."""
import argparse
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import statistics
import zipfile

from lelan_baseline import bearing, load_policy, save, sha256_file


REFLECT = {"left": "right", "right": "left", "center": "center", "absent": "absent"}
PROMPTS = ("archived_cup", "bare_cup", "bottle_control")


def prepare(archive, replay, out):
    source = json.loads(replay.read_text())
    out.mkdir(parents=True, exist_ok=False)
    images = out / "inputs"
    images.mkdir()
    cases = []
    with zipfile.ZipFile(archive) as z:
        for record in source:
            member = PurePosixPath(record["source_member"])
            image = z.read(str(member))
            digest = hashlib.sha256(image).hexdigest()
            if digest != record["image_sha256"]:
                raise ValueError(f"{member}: source differs from the original replay")
            label_member = member.with_name("labels.json")
            label_bytes = z.read(str(label_member))
            label = json.loads(label_bytes)
            scene = record["scene"]
            if Path(scene).name != scene:
                raise ValueError("invalid scene identifier")
            cup = label["expected"]["cup"]
            if cup not in REFLECT or label["prompts"]["cup"] != "Approach the cup.":
                raise ValueError("unexpected archived cup label or instruction")
            (images / (scene + ".jpg")).write_bytes(image)
            for mirrored in (False, True):
                position = REFLECT[cup] if mirrored else cup
                prompts = (label["prompts"]["cup"], "cup", "Approach the bottle.")
                for variant, prompt in zip(PROMPTS, prompts):
                    target_label = None if variant == "bottle_control" else position
                    cases.append(dict(scene=scene, source_member=str(member),
                                      image_sha256=digest, labels_member=str(label_member),
                                      labels_sha256=hashlib.sha256(label_bytes).hexdigest(),
                                      archive_cup_label=cup, mirrored=mirrored, variant=variant,
                                      prompt=prompt, requested_target_label=target_label))
    save(out / "cases.json", cases)


def predict(args):
    import torch

    from lelan_edge import Policy, read_cases

    if sha256_file(args.weights) != args.sha256:
        raise ValueError("checkpoint failed SHA-256 verification")
    args.out.mkdir(parents=True, exist_ok=False)
    cases, samples = read_cases(args.inputs)
    torch.manual_seed(0)
    torch.set_num_threads(2)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    policy = Policy(load_policy(args.weights).cuda().eval(), "decoded-rgb-to-actions")
    rows = []
    with torch.inference_mode():
        for repeat, order in enumerate((range(len(cases)), reversed(range(len(cases)))), start=1):
            for i in order:
                actions = policy.predict(samples[i])[0]
                if tuple(actions.shape) != (24, 2) or not torch.isfinite(actions).all():
                    raise ValueError("invalid action horizon")
                rows.append(dict(**cases[i], repeat=repeat, actions=actions.tolist()))
    save(args.out / "predictions.json", rows)
    save(args.out / "runtime.json", dict(weights_sha256=args.sha256, precision="FP32",
                                         cases_sha256=sha256_file(args.inputs / "cases.json"),
                                         torch=str(torch.__version__), cuda=torch.version.cuda,
                                         gpu=torch.cuda.get_device_name(0), tf32=False,
                                         cases=len(cases), forward_passes=len(rows)))


def first_action(row):
    horizon = row["actions"]
    if len(horizon) != 24 or any(len(pair) != 2 or not all(map(math.isfinite, pair))
                                 for pair in horizon):
        raise ValueError("invalid action horizon")
    return horizon[0]


def delta(a, b):
    return [abs(x - y) for x, y in zip(a, b)]


def analyze(rows):
    by_key = {}
    scenes = {}
    identities = {}
    if not rows:
        raise ValueError("empty replay")
    for row in rows:
        first_action(row)
        cup_label = row["archive_cup_label"]
        if cup_label not in REFLECT or row["variant"] not in PROMPTS:
            raise ValueError("unknown label or prompt variant")
        if type(row["mirrored"]) is not bool or row["repeat"] not in (1, 2):
            raise ValueError("unexpected orientation or repeat")
        expected = REFLECT[cup_label] if row["mirrored"] else cup_label
        if row["variant"] == "bottle_control":
            expected = None
        if expected != row["requested_target_label"]:
            raise ValueError("requested-target label disagrees with the archive or control")
        identity = (row["image_sha256"], row["labels_sha256"], cup_label)
        if identities.setdefault(row["scene"], identity) != identity:
            raise ValueError("source changed within a paired scene")
        key = (row["scene"], row["mirrored"], row["variant"], row["repeat"])
        if key in by_key:
            raise ValueError(f"duplicate observation: {key}")
        by_key[key] = row
        scenes[row["scene"]] = row["archive_cup_label"]
    if len(by_key) != len(scenes) * 2 * len(PROMPTS) * 2:
        raise ValueError("incomplete set of paired predictions")
    repeat_max = [0.0, 0.0]
    pairs = []
    absent = []
    scores = []
    for scene, label in scenes.items():
        for mirrored in (False, True):
            measures = {}
            for variant in PROMPTS:
                a = by_key[(scene, mirrored, variant, 1)]
                b = by_key[(scene, mirrored, variant, 2)]
                if a["prompt"] != b["prompt"]:
                    raise ValueError("repeat prompt changed")
                for x, y in zip(a["actions"], b["actions"]):
                    for i in (0, 1):
                        repeat_max[i] = max(repeat_max[i], abs(x[i] - y[i]))
                expected = a["requested_target_label"]
                v, w = first_action(a)
                measures[variant] = a
                if expected == "absent":
                    absent.append(dict(scene=scene, mirrored=mirrored, variant=variant,
                                       first_linear_m_s=v, first_yaw_rad_s=w))
                if expected in ("left", "center", "right"):
                    expected_turn = "straight" if expected == "center" else expected
                    scores.append(dict(scene=scene, mirrored=mirrored, variant=variant,
                                       expected=expected, predicted=bearing(w), correct=bearing(w) == expected_turn))
            for variant in PROMPTS[1:]:
                ref = measures[PROMPTS[0]]
                result = measures[variant]
                initial_ref, initial_result = first_action(ref), first_action(result)
                first = delta(initial_ref, initial_result)
                all_steps = [delta(x, y) for x, y in zip(ref["actions"], result["actions"])]
                turn_changed = bearing(initial_ref[1]) != bearing(initial_result[1])
                pairs.append(dict(scene=scene, mirrored=mirrored, variant=variant, cup_label=label,
                                  first_abs_delta_m_s=first[0], first_abs_delta_rad_s=first[1],
                                  horizon_max_abs_delta=[max(s[i] for s in all_steps) for i in (0, 1)],
                                  turn_changed=turn_changed))
    prompt_summary = {}
    for variant in PROMPTS[1:]:
        group = [p for p in pairs if p["variant"] == variant]
        prompt_summary[variant] = {
            "paired_views": len(group),
            "first_turn_class_changes": sum(p["turn_changed"] for p in group),
            "median_first_abs_linear_m_s": statistics.median(p["first_abs_delta_m_s"] for p in group),
            "median_first_abs_yaw_rad_s": statistics.median(p["first_abs_delta_rad_s"] for p in group),
            "max_abs_horizon_delta": [max(p["horizon_max_abs_delta"][i] for p in group) for i in (0, 1)],
        }
    label_counts = {x: list(scenes.values()).count(x) for x in REFLECT}
    return dict(unique_frames=len(scenes), frames_by_cup_label=label_counts,
                repeat_max_abs_horizon_delta=repeat_max, annotated_cup_scores=scores,
                absent_cup=absent, prompt_changes=prompt_summary, paired_differences=pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    p = commands.add_parser("prepare")
    p.add_argument("--archive", required=True, type=Path)
    p.add_argument("--replay", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p = commands.add_parser("predict")
    p.add_argument("--weights", required=True, type=Path)
    p.add_argument("--sha256", required=True)
    p.add_argument("--inputs", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p = commands.add_parser("analyze")
    p.add_argument("predictions", type=Path)
    args = parser.parse_args()
    if args.cmd == "prepare":
        prepare(args.archive, args.replay, args.out)
    elif args.cmd == "predict":
        predict(args)
    else:
        print(json.dumps(analyze(json.loads(args.predictions.read_text())), indent=2, allow_nan=False))
