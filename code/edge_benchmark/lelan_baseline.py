"""Off-robot LeLaN baseline. Prepare public scenes, then evaluate released weights on CPU.

    python lelan_baseline.py prepare --out experiment
    PYTHONPATH=/path/to/LeLaN/train python lelan_baseline.py evaluate \
        --out experiment --weights /path/to/wo_col_loss_wo_temp.pth

See the matching GitHub Actions workflow for pinned dependencies.
"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen


LELAN_REVISION = "a41d478cb966eabce78af2b79e6cbfef3aebd589"
COCO_REVISION = "597a114549f376f20ab93a84f776f588c99163e3"
COCO_ROOT = f"https://raw.githubusercontent.com/lightly-ai/coco128_yolo/{COCO_REVISION}/object_detection"
SCENES = {
    "000000004495": ("a3058b9ee17ce281590cc744dada80887dba8f04", [(56, "chair"), (57, "couch")]),
    "000000000802": ("d8d118426b28e4b59dca9188b2fd1e908f7f60e7", [(69, "oven"), (72, "refrigerator")]),
}
STANFORD_CHECKPOINT_SHA256 = "654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48"
STRAIGHT_BAND_RAD_S = 0.01


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def fetch(url):
    with urlopen(url, timeout=30) as response:
        return response.read()


def prepare(out):
    from PIL import Image

    inputs = out / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)
    cases = []
    for scene, (blob, targets) in SCENES.items():
        url = f"{COCO_ROOT}/images/val2017/{scene}.jpg"
        data = fetch(url)
        git_header = f"blob {len(data)}\0".encode()
        if hashlib.sha1(git_header + data).hexdigest() != blob:
            raise ValueError(f"{scene}: image disagrees with the pinned Git object")
        path = inputs / f"{scene}.jpg"
        path.write_bytes(data)
        with Image.open(path) as image:
            image.verify()
        label_url = f"{COCO_ROOT}/labels/val2017/{scene}.txt"
        boxes = [row.split() for row in fetch(label_url).decode().splitlines() if row.strip()]
        for class_id, prompt in targets:
            (target,) = [row for row in boxes if int(row[0]) == class_id]
            x = float(target[1])
            if not (0 <= x < 0.4 or 0.6 < x <= 1):
                raise ValueError(f"{scene}: ambiguous annotated bearing for {prompt}")
            for mirrored in (False, True):
                center_x = 1 - x if mirrored else x
                cases.append(dict(scene=scene, image_url=url, labels_url=label_url, prompt=prompt,
                                  image_sha256=hashlib.sha256(data).hexdigest(), mirrored=mirrored,
                                  annotated_center_x=center_x, expected="left" if center_x < 0.5 else "right"))
    save(out / "cases.json", cases)
    print(f"Prepared {len(cases)} labeled prompt cases from {len(SCENES)} independent scenes.")


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_policy(weights):
    import torch
    from clip.model import CLIP
    from vint_train.models.lelan.lelan import DenseNetwork_lelan, LeLaN_clip
    from vint_train.models.lelan.lelan_comp import LeLaN_clip_FiLM
    from vint_train.models.nomad.nomad_vint import replace_bn_with_gn

    # Architecture from the release's train/config/lelan.yaml and ViT-B/32 config.
    # The checkpoint contains the text encoder; strict loading validates every tensor.
    vision = LeLaN_clip_FiLM(context_size=0, obs_encoding_size=256, mha_num_attention_heads=4,
                              mha_num_attention_layers=4, mha_ff_dim_factor=4, feature_size=4096,
                              clip_type="ViT-B/32")
    text = CLIP(embed_dim=512, image_resolution=224, vision_layers=12, vision_width=768,
                vision_patch_size=32, context_length=77, vocab_size=49408, transformer_width=512,
                transformer_heads=8, transformer_layers=12)
    model = LeLaN_clip(replace_bn_with_gn(vision), DenseNetwork_lelan(256, 24), text)
    state = torch.load(weights, map_location="cpu", weights_only=True)
    model.load_state_dict(state, strict=True)
    return model.float().eval()


def process_observation(rgb):
    from torchvision.transforms import functional as transforms

    tensor = transforms.to_tensor(rgb.resize((224, 224)))
    return transforms.normalize(tensor, [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]).unsqueeze(0)


def predict_actions(model, observation, tokens):
    import torch

    embedding = model("text_encoder", inst_ref=tokens)
    condition = model("vision_encoder", obs_img=observation, feat_text=embedding.float())
    v, w = model("dist_pred_net", obsgoal_cond=condition)
    return torch.stack((v, w), dim=-1)


def bearing(angular):
    if abs(angular) <= STRAIGHT_BAND_RAD_S:
        return "straight"
    return "left" if angular > 0 else "right"


def evaluate(out, weights, checkpoint_label):
    import clip
    import torch
    from PIL import Image, ImageOps

    torch.set_num_threads(2)
    torch.manual_seed(0)
    checkpoint_sha256 = sha256_file(weights)
    if checkpoint_label == "stanford-mobipi-external-finetune" and checkpoint_sha256 != STANFORD_CHECKPOINT_SHA256:
        raise ValueError("Stanford checkpoint differs from the first verified run")
    model = load_policy(weights)
    rows = []
    for case in json.loads((out / "cases.json").read_text()):
        path = out / "inputs" / (case["scene"] + ".jpg")
        if sha256_file(path) != case["image_sha256"]:
            raise ValueError(f"Image changed: {path}")
        with Image.open(path) as image:
            rgb = image.convert("RGB")
            if case["mirrored"]:
                rgb = ImageOps.mirror(rgb)
            observation = process_observation(rgb)
        tokens = clip.tokenize([case["prompt"]])
        repeated = []
        with torch.inference_mode():
            for _ in range(2):
                actions = predict_actions(model, observation, tokens)
                if actions.shape != (1, 24, 2) or not torch.isfinite(actions).all():
                    raise ValueError("Invalid prediction shape or non-finite output")
                repeated.append(actions[0])
        torch.testing.assert_close(repeated[0], repeated[1], rtol=0, atol=1e-6)
        linear, angular = repeated[0][0].tolist()
        predicted = bearing(angular)
        rows.append(dict(**case, first_linear_m_s=linear, first_angular_rad_s=angular,
                         predicted=predicted, bearing_match=(predicted == case["expected"]),
                         actions_m_s_rad_s=repeated[0].tolist()))
    summary = dict(upstream_revision=LELAN_REVISION, checkpoint_label=checkpoint_label,
                   checkpoint_filename=weights.name, weights_sha256=checkpoint_sha256,
                   device="cpu", torch_version=str(torch.__version__), precision="FP32",
                   straight_band_rad_s=STRAIGHT_BAND_RAD_S, distinct_photos=len(SCENES),
                   correct=sum(row["bearing_match"] for row in rows), cases=len(rows))
    save(out / "predictions.json", dict(summary=summary, predictions=rows))
    for row in rows:
        fields = ("scene", "prompt", "mirrored", "expected", "predicted", "first_angular_rad_s", "bearing_match")
        print(json.dumps({key: row[key] for key in fields}))
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    phases = parser.add_subparsers(dest="phase", required=True)
    for name in ("prepare", "evaluate"):
        cmd = phases.add_parser(name)
        cmd.add_argument("--out", type=Path, required=True)
        if name == "evaluate":
            cmd.add_argument("--weights", type=Path, required=True)
            cmd.add_argument("--checkpoint-label", default="user-supplied")
    args = parser.parse_args()
    if args.phase == "prepare":
        prepare(args.out)
    else:
        evaluate(args.out, args.weights, args.checkpoint_label)
