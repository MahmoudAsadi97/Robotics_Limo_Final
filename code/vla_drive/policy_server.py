"""LeLaN inference server for the live bridge. Runs inside the GPU container, no ROS, no network.

Request: header {"id", "prompt"} + JPEG bytes. Reply: {"id", "actions" (24 x [v, w]),
"infer_ms", "weights_sha256", "precision"} or {"id", "error"}. Text embeddings are cached
per prompt. One client at a time; the bridge reconnects if the socket drops.
"""
import argparse
import io
import os
from pathlib import Path
import socket
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'edge_benchmark'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import protocol  # noqa: E402


class Policy:
    def __init__(self, weights, sha256, precision, device='cuda'):
        import torch
        from lelan_baseline import load_policy, sha256_file
        if sha256_file(weights) != sha256:
            raise ValueError('checkpoint SHA-256 mismatch')
        self.torch, self.device, self.precision, self.sha256 = torch, device, precision, sha256
        self.model = load_policy(weights).to(device).eval()
        self.text = {}

    def embed(self, prompt):
        import clip
        if prompt not in self.text:
            if len(self.text) > 64:
                self.text.clear()
            tokens = clip.tokenize([prompt]).to(self.device)
            self.text[prompt] = self.model('text_encoder', inst_ref=tokens).float()
        return self.text[prompt]

    def predict(self, jpeg, prompt):
        from PIL import Image
        from lelan_baseline import process_observation
        torch = self.torch
        with Image.open(io.BytesIO(jpeg)) as image:
            observation = process_observation(image.convert('RGB')).to(self.device)
        start = time.perf_counter()
        with torch.no_grad(), torch.autocast('cuda', dtype=torch.float16, enabled=self.precision == 'amp-fp16'):
            condition = self.model('vision_encoder', obs_img=observation, feat_text=self.embed(prompt))
            v, w = self.model('dist_pred_net', obsgoal_cond=condition)
            actions = torch.stack((v, w), dim=-1).float()[0].cpu()
        if self.device == 'cuda':
            torch.cuda.synchronize()
        if not torch.isfinite(actions).all() or tuple(actions.shape) != (24, 2):
            raise ValueError('nonfinite or misshaped policy output')
        return actions.tolist(), (time.perf_counter() - start) * 1e3


def serve(args):
    policy = Policy(args.weights, args.sha256, args.precision, args.device)
    path = Path(args.socket)
    if path.exists():
        path.unlink()
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    os.chmod(path, 0o660)
    server.listen(1)
    # Warm up so the first live request is not a cold start.
    from PIL import Image
    buffer = io.BytesIO()
    Image.new('RGB', (640, 480)).save(buffer, format='JPEG')
    for _ in range(3):
        policy.predict(buffer.getvalue(), 'warm up')
    print(f'policy server ready on {path} ({args.precision}, {policy.sha256[:12]})', flush=True)
    while True:
        conn, _ = server.accept()
        with conn:
            while True:
                try:
                    header, payload = protocol.receive(conn)
                except (ConnectionError, ValueError):
                    break
                reply = dict(id=header.get('id'), weights_sha256=policy.sha256, precision=args.precision)
                try:
                    prompt = header['prompt']
                    if not isinstance(prompt, str) or not prompt.strip() or not payload:
                        raise ValueError('missing prompt or image')
                    reply['actions'], reply['infer_ms'] = policy.predict(payload, prompt)
                    if args.device == 'cuda':
                        reply['gpu_peak_mb'] = policy.torch.cuda.max_memory_allocated() / 2 ** 20
                except Exception as exc:  # report to the bridge, which treats any error as stop
                    reply['error'] = f'{type(exc).__name__}: {exc}'
                protocol.send(conn, reply)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--weights', type=Path, required=True)
    parser.add_argument('--sha256', required=True)
    parser.add_argument('--socket', required=True)
    parser.add_argument('--precision', choices=('fp32', 'amp-fp16'), default='fp32')
    parser.add_argument('--device', choices=('cuda', 'cpu'), default='cuda')
    serve(parser.parse_args())
