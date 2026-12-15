"""Eager text-only view of the pinned OpenAI CLIP ViT-B/32 encoder used by LeLaN."""
import torch
from clip.model import CLIP, LayerNorm, Transformer

FORMAT = "lelan-clip-text-v1"


class PromptEncoder(torch.nn.Module):
    """Match the published text path while omitting its unused CLIP image tower."""

    def __init__(self):
        super().__init__()
        self.context_length = 77
        width = 512
        self.token_embedding = torch.nn.Embedding(49408, width)
        self.positional_embedding = torch.nn.Parameter(torch.empty(self.context_length, width))
        self.transformer = Transformer(width, layers=12, heads=8, attn_mask=CLIP.build_attention_mask(self))
        self.ln_final = LayerNorm(width)
        self.text_projection = torch.nn.Parameter(torch.empty(width, 512))

    @property
    def dtype(self):
        # The source policy is loaded FP32. Upstream queries this via its image tower.
        return self.token_embedding.weight.dtype

    def forward(self, tokens):
        return CLIP.encode_text(self, tokens)


def load_text_artifact(path):
    payload = torch.load(path, map_location="cpu", weights_only=True)
    if payload.get("format") != FORMAT:
        raise ValueError("unsupported LeLaN compact text artifact")
    encoder = PromptEncoder()
    encoder.load_state_dict(payload["state_dict"], strict=True)
    return encoder.eval()
