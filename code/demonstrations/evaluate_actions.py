"""Measure held-out LeLaN action error on complete, previously assigned trajectories."""
import argparse
import json
from pathlib import Path
import sys

from finetune import conditions
from prepare import file_hash, validate_format


def check_training_record(record_path, manifest_hash, checkpoint_hash, provenance):
    record = json.loads(record_path.read_text())
    if (record["manifest_sha256"], record["checkpoint_sha256"], record["provenance"]) != (
        manifest_hash, checkpoint_hash, provenance
    ):
        raise ValueError("training record does not match the held-out split, checkpoint and provenance")


def evaluate(args):
    import torch
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "edge_benchmark"))
    from lelan_baseline import load_policy

    manifest_path = args.dataset / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    validate_format(manifest)
    if manifest["provenance"] != args.provenance or file_hash(args.weights) != args.weights_sha256:
        raise ValueError("provenance or checkpoint digest mismatch")
    if args.training_record:
        check_training_record(args.training_record, file_hash(manifest_path), args.weights_sha256, args.provenance)
    torch.set_num_threads(2)
    model = load_policy(args.weights).to(args.device).eval()
    rows = []
    with torch.no_grad():
        for traj in manifest["trajectories"]:
            if traj["split"] != "test":
                continue
            features, reference, mask = conditions(model, args.dataset, [traj], args.device, manifest)
            predictions = []
            for block in features.split(32):
                v, w = model("dist_pred_net", obsgoal_cond=block.to(args.device))
                predictions.append(torch.stack([v, w], dim=-1).cpu())
            predicted = torch.cat(predictions)
            absolute = (predicted[mask] - reference[mask]).abs()
            first = (predicted[:, 0] - reference[:, 0]).abs()
            stop = (reference[:, 0] == 0).all(dim=1)
            if not torch.isfinite(predicted).all() or not torch.isfinite(absolute).all():
                raise ValueError("nonfinite held-out error")
            rows.append(dict(trajectory_id=traj["trajectory_id"], group_id=traj["group_id"],
                             windows=len(features), first_action_mae=first.mean(dim=0).tolist(),
                             observed_pairs=len(absolute), pairs_per_step=mask.sum(dim=0).tolist(),
                             first_action_stop_windows=int(stop.sum()),
                             first_action_stop_mae=first[stop].mean(dim=0).tolist() if stop.any() else None,
                             horizon_mae=absolute.mean(dim=0).tolist()))
    if not rows:
        raise ValueError("empty held-out split")
    return dict(provenance=args.provenance, manifest_sha256=file_hash(manifest_path),
                weights_sha256=args.weights_sha256, device=args.device,
                checkpoint_source="locally_trained" if args.training_record else "external_baseline",
                units=["m/s", "rad/s"], per_trajectory=rows,
                macro_horizon_mae=[sum(r["horizon_mae"][i] for r in rows) / len(rows) for i in range(2)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("weights", type=Path)
    parser.add_argument("--weights-sha256", required=True)
    parser.add_argument("--provenance", choices=("physical", "simulation", "synthetic"), required=True)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--training-record", type=Path, help="training.json for a locally fitted checkpoint")
    source.add_argument("--external-baseline", action="store_true", help="evaluate an independently sourced baseline")
    print(json.dumps(evaluate(parser.parse_args()), indent=2, allow_nan=False))
