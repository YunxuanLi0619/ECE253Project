"""One real combo photo through P0, P1 (deblur, rectify, deshadow), P2 (deshadow before rectify) and
P4 (deshadow before deblur): full view on top, a zoomed text crop below."""
import sys
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from common.image import load_gray
from eval.dataset import image_paths
from eval.pipeline import run_pipelines

STEPS = {"B": "wiener", "R": "persp", "S": "shadow"}  # the primary chain (best P1 on tuning combos)
ORDERS = {"P1 B→R→S": "BRS", "P2 B→S→R": "BSR", "P4 R→S→B": "RSB"}


def main(stem: str, cers: dict, out: Path) -> None:
    cv2.setNumThreads(1)
    g = load_gray(image_paths(Path("data/ECE_253_Project_pictures_files/images"))[stem + ".jpg"])
    res = run_pipelines(g, {k: [STEPS[c] for c in v] for k, v in ORDERS.items()})
    panels = [("P0 input", g)] + [(k, res[k][0]) for k in ORDERS]
    fig, axes = plt.subplots(2, 4, figsize=(12, 7.4), gridspec_kw={"height_ratios": [2.2, 1]})
    for j, (name, img) in enumerate(panels):
        axes[0, j].imshow(img, cmap="gray", vmin=0, vmax=255)
        axes[0, j].set_title(f"{name}\nCER {100 * cers[name.split()[0]]:.0f}%", fontsize=10)
        h, w = img.shape
        axes[1, j].imshow(img[int(0.30 * h):int(0.40 * h), int(0.15 * w):int(0.65 * w)], cmap="gray", vmin=0, vmax=255)
        for ax in axes[:, j]:
            ax.set_xticks([]), ax.set_yticks([])
    fig.tight_layout()
    fig.savefig(out, dpi=150, bbox_inches="tight", pad_inches=0.05)


if __name__ == "__main__":
    import json
    stem = sys.argv[1]
    d = {r["filename"]: r for r in json.loads(Path("results/stage5/order/primary/results.json").read_text())["images"]}
    r = d[stem + ".jpg"]
    cers = {"P0": r["p0_cer"], **{p: r["pipelines"][p]["cer"] for p in ("P1", "P2", "P4")}}
    main(stem, cers, Path(sys.argv[2]))
