"""Extract and verify the FP32 text encoder required for raw-prompt LeLaN deployment."""
import argparse
import json
from pathlib import Path

from lelan_baseline import load_policy, sha256_file


def export(weights, digest, output):
    import clip
    import torch
    from lelan_text import FORMAT, PromptEncoder, load_text_artifact

    if sha256_file(weights) != digest:
        raise ValueError("checkpoint digest differs")
    output.mkdir(parents=True, exist_ok=False)
    torch.manual_seed(0)
    torch.set_num_threads(2)
    full_text = load_policy(weights).text_encoder
    required_keys = PromptEncoder().state_dict().keys()
    state = {k: v for k, v in full_text.state_dict().items() if k in required_keys}
    path = output / "clip_text_fp32.pth"
    torch.save(dict(format=FORMAT, source_sha256=digest, state_dict=state), path)
    restored = load_text_artifact(path)
    prompts = ["cup", "Go to the blue bottle in front and stop.", "refrigerator", "chair"]
    errors = []
    with torch.inference_mode():
        for prompt in prompts:
            tokens = clip.tokenize([prompt])
            expected, actual = full_text.encode_text(tokens), restored(tokens)
            if actual.shape != (1, 512) or not torch.isfinite(actual).all():
                raise ValueError("invalid exported embedding")
            torch.testing.assert_close(actual, expected, rtol=0, atol=1e-5)
            errors.append((actual - expected).abs().max().item())
    result = dict(format=FORMAT, source_sha256=digest, artifact_sha256=sha256_file(path),
                  bytes=path.stat().st_size, tensors=len(state), torch=str(torch.__version__),
                  inputs="1 × 77 CLIP tokens, int64", output="1 × 512 FP32",
                  prompts=prompts, max_abs_cpu_embedding_errors=errors)
    (output / "text-manifest.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    export(args.weights, args.sha256, args.out)
