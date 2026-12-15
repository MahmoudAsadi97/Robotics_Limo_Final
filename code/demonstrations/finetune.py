"""Fit only the LeLaN action head to prepared teleoperation windows, without ROS."""
import argparse
import copy
import json
import math
from pathlib import Path
import platform
import sys
import time

from prepare import file_hash, HORIZON, validate_format, validate_window


def conditions(model, root, trajectories, device, manifest):
    import clip
    import torch
    from PIL import Image
    from torchvision import transforms

    transform = transforms.Compose([transforms.ToTensor(), transforms.Normalize(
        [0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
    features, labels, masks = [], [], []
    with torch.no_grad():
        for traj in trajectories:
            folder = root / traj["trajectory_id"]
            tokens = clip.tokenize([traj["instruction"]]).to(device)
            text = model("text_encoder", inst_ref=tokens).float()
            index = folder / "windows.json"
            if file_hash(index) != traj["windows_sha256"]:
                raise ValueError(f"{index}: action window digest mismatch")
            for row in json.loads(index.read_text()):
                path = folder / row["frame"]
                if file_hash(path) != row["frame_sha256"]:
                    raise ValueError(f"{path}: RGB digest mismatch")
                with Image.open(path) as image:
                    pixels = transform(image.convert("RGB").resize((224, 224))).unsqueeze(0).to(device)
                obs = model("vision_encoder", obs_img=pixels, feat_text=text)
                validate_window(row, manifest)
                actions = torch.tensor(row["actions"], dtype=torch.float32)
                if actions.shape != (len(row["actions"]), 2) or not torch.isfinite(actions).all():
                    raise ValueError("invalid action horizon")
                if (actions[:, 0] < 0).any() or (actions[:, 0] > 0.5).any() or (actions[:, 1].abs() > 1).any():
                    raise ValueError("reference velocity outside the representable LeLaN head range")
                features.append(obs.detach().cpu())
                # NaN marks storage outside supervision. Both loss and MAE select observed
                # pairs before arithmetic, so an unavailable label never becomes a stop.
                padded = actions.new_full((HORIZON, 2), float('nan'))
                padded[:len(actions)] = actions
                labels.append(padded)
                masks.append(torch.arange(HORIZON) < len(actions))
    if not labels:
        raise ValueError("split contains no windows")
    return torch.cat(features), torch.stack(labels), torch.stack(masks)


def fit(args):
    import torch
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "edge_benchmark"))
    from lelan_baseline import load_policy, LELAN_REVISION

    manifest_path = args.dataset / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    validate_format(manifest)
    if manifest["provenance"] != args.provenance or file_hash(args.weights) != args.weights_sha256:
        raise ValueError("dataset provenance or initial checkpoint digest mismatch")
    if args.epochs < 1 or args.batch_size < 1 or not math.isfinite(args.lr) or args.lr <= 0:
        raise ValueError("invalid training schedule")
    torch.manual_seed(args.seed)
    torch.set_num_threads(2)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    args.output.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    model = load_policy(args.weights).to(args.device).eval()
    model.requires_grad_(False)
    head = model.dist_pred_net.requires_grad_(True)
    data = {}
    for split in ("train", "validation"):
        trajectories = [r for r in manifest["trajectories"] if r["split"] == split]
        data[split] = conditions(model, args.dataset, trajectories, args.device, manifest)
    optimizer = torch.optim.AdamW(head.parameters(), lr=args.lr)
    scale = torch.tensor([0.5, 1.0], device=args.device)
    logs, best_loss, best_weights, best_epoch = [], math.inf, None, None
    for epoch in range(1, args.epochs + 1):
        losses = {}
        for split, (features, labels, masks) in data.items():
            training = split == "train"
            head.train(training)
            order = torch.randperm(len(labels)) if training else torch.arange(len(labels))
            total, pairs = 0.0, 0
            for batch in order.split(args.batch_size):
                with torch.set_grad_enabled(training):
                    v, w = head(features[batch].to(args.device))
                    predicted = torch.stack((v, w), dim=-1)
                    if not torch.isfinite(predicted).all():
                        raise ValueError('nonfinite policy prediction')
                    observed = masks[batch]
                    predicted = predicted[observed.to(args.device)]
                    targets = labels[batch][observed].to(args.device)
                    error = (predicted - targets) / scale
                    loss = error.square().mean()
                    if not torch.isfinite(loss):
                        raise ValueError("nonfinite action loss")
                    if training:
                        optimizer.zero_grad()
                        loss.backward()
                        optimizer.step()
                total += loss.item() * len(targets)
                pairs += len(targets)
            losses[split] = total / pairs
        logs.append(dict(epoch=epoch, **losses))
        if losses["validation"] < best_loss:
            best_loss, best_epoch = losses["validation"], epoch
            best_weights = copy.deepcopy(head.state_dict())
        with (args.output / "losses.jsonl").open("a") as out:
            out.write(json.dumps(logs[-1], allow_nan=False) + "\n")
    head.load_state_dict(best_weights)
    checkpoint = args.output / "best.pth"
    torch.save(model.cpu().state_dict(), checkpoint)
    metadata = dict(provenance=args.provenance, initial_sha256=args.weights_sha256,
                    manifest_sha256=file_hash(manifest_path), checkpoint_sha256=file_hash(checkpoint),
                    dataset_index_sha256=manifest["index_sha256"], architecture_revision=LELAN_REVISION,
                    torch=str(torch.__version__), python=platform.python_version(), device=args.device,
                    hardware=torch.cuda.get_device_name() if args.device == "cuda" else platform.machine(),
                    seed=args.seed, batch_size=args.batch_size, epochs=args.epochs, learning_rate=args.lr,
                    trainable="dist_pred_net", optimizer="AdamW", loss="velocity-scale-normalized MSE",
                    dataset_format=manifest['format_version'],
                    observed_pairs={split: int(tensors[2].sum()) for split, tensors in data.items()},
                    windows={s: len(d[1]) for s, d in data.items()}, best_validation_epoch=best_epoch,
                    best_validation_loss=best_loss, elapsed_s=time.monotonic()-start)
    (args.output / "training.json").write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--weights-sha256", required=True)
    parser.add_argument("--provenance", choices=("physical", "simulation", "synthetic"), required=True)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--seed", type=int, default=42)
    fit(parser.parse_args())
