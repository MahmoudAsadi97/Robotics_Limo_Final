"""Plot the measured latency distributions from the December Jetson experiments."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main(output):
    root = Path(__file__).resolve().parents[1] / "experiments"
    raw = json.loads((root / "EXP_EDGE_20261211_LELAN/comparison.json").read_text())
    model = {(row["scope"], row["precision"]): row for row in raw}
    cached = json.loads((root / "EXP_EDGE_20261211_ONNX/comparison.json").read_text())
    cached = {row["precision"]: row for row in cached}
    groups = [
        ("Decoded RGB and text through CPU action output",
         [model["decoded-rgb-to-actions", "fp32"], model["decoded-rgb-to-actions", "amp-fp16"]]),
        ("Prepared GPU inputs through full policy output",
         [model["model-only", "fp32"], model["model-only", "amp-fp16"]]),
        ("GPU image and cached text embedding through action head",
         [cached["fp32"], cached["tensorrt-fp16"]]),
    ]
    fig, axes = plt.subplots(3, 1, figsize=(8.5, 6), sharex=True)
    colors = ("#30475e", "#147d73")
    for idx, (ax, (title, rows)) in enumerate(zip(axes, groups)):
        for y, row in enumerate(rows):
            mean, p95 = (row["latency_" + key + "_ms"] for key in ("mean", "p95"))
            ax.barh([y], [mean], height=0.46, color=colors[y])
            ax.plot([mean, p95], [y, y], color=colors[y], lw=1.6)
            ax.plot([p95], [y], marker="|", ms=9, color=colors[y])
            ax.text(p95 + 0.9, y, f"{mean:.1f} / {p95:.1f}", va="center", fontsize=9)
        ax.set_yticks([0, 1])
        ax.set_yticklabels(["PyTorch FP32", "FP16 autocast" if idx < 2 else "TensorRT FP16"])
        ax.invert_yaxis()
        ax.set_title(title, fontsize=11, loc="left")
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#dce1e4")
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
    axes[-1].set_xlim(0, 74)
    axes[-1].set_xlabel("Latency in milliseconds · bar = mean, whisker = p95")
    fig.suptitle("LeLaN inference on Jetson Orin Nano", x=0.19, y=0.985, ha="left", fontsize=16)
    fig.text(0.19, 0.935, "Stanford Mobiπ checkpoint · batch 1 · 160 timed calls per row", fontsize=10)
    fig.subplots_adjust(left=0.19, right=0.96, top=0.83, bottom=0.11, hspace=0.85)
    fig.savefig(output, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output)
