"""Before/after figure for the three single-defect methods (stage 2 outputs, test split)."""
import sys
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from common.image import load_gray
from eval.dataset import image_paths

IMG = Path("data/ECE_253_Project_pictures_files/images")
CASES = [("Perspective", "p03_persp_2", "persp", 0.38, 0.01, "full"),
         ("Shadow", "p08_shadow_2", "shadow", 0.66, 0.02, "full"),
         ("Motion blur", "p14_blur_3", "wiener", 0.43, 0.01, "crop")]


def crop(img, frac=(0.45, 0.36, 0.05, 0.13)):
    h, w = img.shape
    y, x, ch, cw = frac
    return img[int(y * h):int((y + ch) * h), int(x * w):int((x + cw) * w)]


def main(out: Path) -> None:
    paths = image_paths(IMG)
    fig, axes = plt.subplots(2, 3, figsize=(10, 7.2))
    for j, (title, stem, method, c0, c1, mode) in enumerate(CASES):
        before = load_gray(paths[stem + ".jpg"])
        after = cv2.imread(f"results/stage2/{method}/images/{stem}.png", cv2.IMREAD_GRAYSCALE)
        if mode == "crop":
            before, after = crop(before), crop(after)
        for i, (img, cer, lab) in enumerate(((before, c0, "input"), (after, c1, "processed"))):
            ax = axes[i, j]
            ax.imshow(img, cmap="gray", vmin=0, vmax=255)
            ax.set_xticks([]), ax.set_yticks([])
            ax.set_title(f"{title}: {lab}\n{stem}  CER {100 * cer:.0f}%", fontsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=170, bbox_inches="tight", pad_inches=0.05)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
