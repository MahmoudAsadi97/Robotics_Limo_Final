"""Export the fixed-shape visual action head and offline parity cases for TensorRT."""
import argparse
import json
from pathlib import Path

from lelan_baseline import load_policy, process_observation, save, sha256_file
from lelan_edge import read_cases


def export(args):
    import clip
    import onnx
    import torch

    if sha256_file(args.weights) != args.sha256:
        raise ValueError("checkpoint failed SHA-256 verification")
    args.out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(2)
    model = load_policy(args.weights)
    cases, samples = read_cases(args.inputs)

    class ActionHead(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.vision = model.vision_encoder
            self.actions = model.dist_pred_net

        def forward(self, rgb, language):
            # The export needs primitive attention ops in the graph. The eval-mode
            # fused transformer fast path is opaque to this version of ONNX.
            with torch.enable_grad():
                condition = self.vision(rgb, language)
                return torch.stack(self.actions(condition), dim=-1)

    head = ActionHead().eval()
    parity = []
    buffers = {}
    for i, (case, (rgb, prompt)) in enumerate(zip(cases, samples)):
        observation = process_observation(rgb)
        with torch.no_grad():
            embedding = model("text_encoder", inst_ref=clip.tokenize([prompt])).float()
            condition = model("vision_encoder", obs_img=observation, feat_text=embedding)
            original = torch.stack(model("dist_pred_net", obsgoal_cond=condition), dim=-1)
        torch.testing.assert_close(head(observation, embedding), original, rtol=1e-4, atol=1e-5)
        observation.numpy().tofile(str(args.out / f"rgb-{i}.bin"))
        embedding.numpy().tofile(str(args.out / f"language-{i}.bin"))
        for name in (f"rgb-{i}.bin", f"language-{i}.bin"):
            buffers[name] = sha256_file(args.out / name)
        parity.append(dict(**case, actions=original[0].tolist()))
    path = args.out / "lelan.onnx"
    torch.onnx.export(head, (observation, embedding), str(path), opset_version=args.opset,
                      input_names=["rgb", "language"], output_names=["actions"])
    onnx.checker.check_model(str(path))
    save(args.out / "reference.json", parity)
    save(args.out / "buffers.json", buffers)
    print(json.dumps({"onnx_sha256": sha256_file(path), "bytes": path.stat().st_size,
                      "onnx_version": str(onnx.__version__), "opset": args.opset,
                      "weights_sha256": args.sha256, "cases": len(cases)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opset", type=int, choices=(16, 17), default=16)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    export(parser.parse_args())
