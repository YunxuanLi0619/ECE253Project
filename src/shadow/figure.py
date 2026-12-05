"""Slide figures for the shadow results.

  python -m shadow.figure --results results/shadow --images data/images --out results/shadow

fig_shadow_examples.png: for a few photos, the photo as shot, method A on the whole photo and
the improved version A+, each with its CER from results.csv. fig_shadow_cer.png: test-split mean
CER on the shadow photos per document type, one bar per method."""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

import cv2
import matplotlib.pyplot as plt
import numpy as np

from eval.dataset import image_path
from perspective.run import load_upright

from .methods import METHODS

EXAMPLES = ("p02_shadow_2.jpg", "p25_shadow_3.jpg")   # test split: paper page, table page
PANELS = (("As shot (P0)", "P0"), ("A on the whole photo", "A"), ("A+ (A on the page only)", "A+"))
BARS = {"P0": ("No processing (P0)", "#9a9893"), "A": ("A: division + Sauvola", "#2a78d6"),
        "B": ("B: homomorphic filtering", "#eb6834"), "A+": ("A+: A on the page only", "#00b894")}
DOC_TYPES = ("paper", "book", "table", "receipt")
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
THUMB_H = 900

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12, "text.color": INK,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2})


def read_results(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def examples(results: list[dict], images: Path, out: Path) -> Path:
    cer = {(r["filename"], r["variant"]): float(r["cer"]) for r in results}
    fig, axes = plt.subplots(len(EXAMPLES), len(PANELS), figsize=(4.2 * len(PANELS), 5.4 * len(EXAMPLES)),
                             facecolor="white", squeeze=False)
    for row, name in zip(axes, EXAMPLES):
        img = load_upright(image_path(images, name))
        for ax, (title, method) in zip(row, PANELS):
            res = METHODS[method](img)
            res = cv2.cvtColor(res, cv2.COLOR_BGR2RGB) if res.ndim == 3 else cv2.cvtColor(res, cv2.COLOR_GRAY2RGB)
            scale = THUMB_H / res.shape[0]
            ax.imshow(cv2.resize(res, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA))
            ax.set_title(title, fontsize=13, color=INK, pad=6)
            ax.set_xlabel(f"{name}   CER {100 * cer[name, method]:.1f}%", fontsize=12, color=INK2)
            ax.set_xticks([]), ax.set_yticks([])
            for s in ax.spines.values():
                s.set_color(GRID)
    fig.tight_layout()
    path = out / "fig_shadow_examples.png"
    fig.savefig(path, dpi=160, bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    return path


def cer_chart(results: list[dict], out: Path) -> Path:
    test = [r for r in results if r["split"] == "test" and r["condition"] == "shadow"]
    groups = defaultdict(list)
    for r in test:
        groups[r["doc_type"], r["variant"]].append(float(r["cer"]))
        groups["all", r["variant"]].append(float(r["cer"]))
    cats = [d for d in DOC_TYPES if (d, "P0") in groups] + ["all"]
    n_img = {d: len(groups[d, "P0"]) for d in cats}
    variants = [v for v in BARS if (cats[0], v) in groups]
    fig, ax = plt.subplots(figsize=(11, 4.8), facecolor="white")
    x = np.arange(len(cats))
    bw = 0.8 / len(variants)
    for i, v in enumerate(variants):
        label, color = BARS[v]
        vals = [100 * mean(groups[c, v]) for c in cats]
        xs = x + (i - (len(variants) - 1) / 2) * bw
        ax.bar(xs, vals, bw - 0.03, color=color, label=label, zorder=3)
        for xi, val in zip(xs, vals):
            ax.text(xi, val + 1, f"{val:.0f}", ha="center", fontsize=9.5, color=INK2)
    ax.set_xticks(x, [f"{c.capitalize()} ({n_img[c]})" for c in cats])
    ax.set_ylabel("Character error rate (%)")
    ax.grid(axis="y", color=GRID, zorder=0)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(length=0)
    ax.legend(frameon=False, loc="upper left", ncol=len(variants), fontsize=10.5, bbox_to_anchor=(0, 1.02))
    ax.set_ylim(0, max(100 * mean(groups[c, v]) for c in cats for v in variants) * 1.25)
    ax.set_title(f"Real shadow photos, test split: Tesseract CER by document type (photos per type)",
                 loc="left", fontsize=13.5, color=INK, pad=26)
    fig.tight_layout()
    path = out / "fig_shadow_cer.png"
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", type=Path, required=True, help="folder with shadow.run's results.csv")
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    results = read_results(args.results / "results.csv")
    args.out.mkdir(parents=True, exist_ok=True)
    print("wrote", examples(results, args.images, args.out))
    print("wrote", cer_chart(results, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
