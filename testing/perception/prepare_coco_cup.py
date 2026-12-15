"""Select and retrieve an image-disjoint sample from the official COCO2017 validation set."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen


SEED = "limo-nav-cup-presence-v1"
QUOTAS = {"cup": 24, "lookalike": 12, "other": 12}
IMAGE_BASE = "https://s3.amazonaws.com/images.cocodataset.org/val2017/"


def select(data, negative_reserve=False):
    names = {r["name"]: r["id"] for r in data["categories"]}
    cup = names["cup"]
    lookalikes = {names[name] for name in ("bottle", "wine glass", "bowl")}
    annotations = defaultdict(list)
    for row in data["annotations"]:
        annotations[row["image_id"]].append(row)
    groups = defaultdict(list)
    for im in data["images"]:
        anns = annotations[im["id"]]
        cups = [a for a in anns if a["category_id"] == cup]
        if not anns or any(a["iscrowd"] for a in cups):
            continue
        category = "cup" if cups else "other"
        if not cups and any(a["category_id"] in lookalikes for a in anns):
            category = "lookalike"
        boxes = [a["bbox"] for a in cups]
        groups[category].append(dict(image_id=im["id"], filename=im["file_name"],
                                     width=im["width"], height=im["height"], license_id=im["license"],
                                     cup_boxes_xywh=boxes, category=category, label=bool(cups),
                                     source=IMAGE_BASE + im["file_name"]))
    rows = []
    for group, quota in QUOTAS.items():
        ranked = sorted(groups[group], key=lambda r: hashlib.sha256(
            (SEED + "/" + str(r["image_id"])).encode()).hexdigest())
        if negative_reserve:
            if group == "lookalike":
                reserve = ranked[2 * quota:2 * quota + 96]
                if len(reserve) != 96:
                    raise ValueError("insufficient annotated lookalike reserve")
                rows.extend(dict(**row, split="reserve") for row in reserve)
            continue
        if len(ranked) < 2 * quota:
            raise ValueError(f"insufficient eligible images for {group}")
        for i, row in enumerate(ranked[:2 * quota]):
            rows.append(dict(**row, split="calibration" if i < quota else "evaluation"))
    return rows


def prepare(annotations, out, negative_reserve=False):
    out.mkdir(parents=True, exist_ok=False)
    images = out / "images"
    images.mkdir()
    with annotations.open() as stream:
        data = json.load(stream)
    rows = select(data, negative_reserve)

    def download(row):
        with urlopen(row["source"], timeout=20) as response:
            payload = response.read()
        row["image_sha256"] = hashlib.sha256(payload).hexdigest()
        (images / row["filename"]).write_bytes(payload)
        return row

    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(download, rows))
    if len({r["image_sha256"] for r in rows}) != len(rows):
        raise ValueError("duplicate image content in the selected sample")
    output = dict(seed=SEED, annotations_sha256=hashlib.sha256(annotations.read_bytes()).hexdigest(),
                  category_quotas_per_split={"lookalike": 96} if negative_reserve else QUOTAS,
                  license_ids=data["licenses"], images=rows)
    (out / "manifest.json").write_text(json.dumps(output, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("annotations", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--negative-reserve", action="store_true", help="select the next 96 lookalike negatives")
    args = parser.parse_args()
    prepare(args.annotations, args.out, args.negative_reserve)
