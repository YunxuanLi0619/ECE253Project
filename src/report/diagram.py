"""Block diagram of the system: phone photo -> B -> R -> S -> fixed Tesseract -> CER against the PDF text.

  python -m report.diagram results/figures/pipeline.png
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

INK, MUTED, BLUE, ORANGE, GRAY = "#1f2328", "#57606a", "#2a7ad5", "#e8692f", "#8a8984"

BOXES = [  # (title, lines, colour)
    ("Phone photo", ["blur, shadow,", "perspective"], GRAY),
    ("B: deblur", ["cepstrum PSF", "Wiener / R-L"], BLUE),
    ("R: rectify", ["page corners", "homography"], BLUE),
    ("S: deshadow", ["illumination L", "I / L, Sauvola"], BLUE),
    ("Tesseract 5", ["fixed config", "PSM 3, OEM 1"], GRAY),
    ("CER / WER", ["vs. PDF text", "page bootstrap"], ORANGE),
]


def main(out: Path) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 1.75))
    ax.set_xlim(0, 6 * 1.2)
    ax.set_ylim(0, 1.75)
    ax.axis("off")
    w, h, y = 1.0, 0.95, 0.55
    for i, (title, lines, col) in enumerate(BOXES):
        x = 0.1 + 1.2 * i
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    fc="white", ec=col, lw=1.6))
        ax.text(x + w / 2, y + h - 0.2, title, ha="center", va="center", fontsize=8.5,
                color=INK, weight="bold")
        for j, ln in enumerate(lines):
            ax.text(x + w / 2, y + h - 0.47 - 0.21 * j, ln, ha="center", va="center", fontsize=7, color=MUTED)
        if i:
            ax.add_patch(FancyArrowPatch((x - 0.2 + 0.02, y + h / 2), (x - 0.02, y + h / 2),
                                         arrowstyle="-|>", mutation_scale=9, color=INK, lw=1))
    ax.annotate("", xy=(0.1 + 1.2 * 3 + w, 0.42), xytext=(0.1 + 1.2 * 1, 0.42),
                arrowprops=dict(arrowstyle="<->", color=BLUE, lw=0.8))
    ax.text(0.1 + 1.2 * 2 + w / 2, 0.2, "order P1 shown; P2-P6 permute B, R, S (order ablation)",
            ha="center", va="center", fontsize=7, color=BLUE)
    fig.tight_layout(pad=0.1)
    fig.savefig(out, dpi=250)
    plt.close(fig)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
