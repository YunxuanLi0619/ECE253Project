"""Detection overlays: contour vs Hough+RANSAC vs fused on two failure cases."""
import sys
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from common.image import load_gray
from eval.dataset import image_paths
from perspective.contour_homography import find_page
from perspective.hough_ransac import find_page_hough
from perspective.robust import find_page_robust

CASES = ["p31_combo_1", "p07_persp_3"]
COL = {"contour": "#2a78d6", "Hough+RANSAC": "#eb6834", "fused": "#1baf7a"}


def main(out: Path) -> None:
    P = image_paths(Path("data/ECE_253_Project_pictures_files/images"))
    fig, axes = plt.subplots(1, 6, figsize=(12, 3.6))
    for i, stem in enumerate(CASES):
        g = load_gray(P[stem + ".jpg"])
        quads = {"contour": find_page(g), "Hough+RANSAC": find_page_hough(g)[0], "fused": find_page_robust(g)[0]}
        for j, (name, q) in enumerate(quads.items()):
            ax = axes[i * 3 + j]
            ax.imshow(g, cmap="gray")
            if q is not None:
                qq = np.vstack([q, q[:1]])
                ax.plot(qq[:, 0], qq[:, 1], color=COL[name], lw=2.5)
            ax.set_title(f"{stem}\n{name}", fontsize=8)
            ax.set_xticks([]), ax.set_yticks([])
    fig.tight_layout()
    fig.savefig(out, dpi=170, bbox_inches="tight", pad_inches=0.05)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
