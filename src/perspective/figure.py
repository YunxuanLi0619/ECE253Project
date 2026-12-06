"""Side-by-side slide figure: tilted input with detected corners -> Method A rectified page.

  python -m perspective.figure --image data/images/p01_persp_3.jpg --out results/persp_A/fig_p01_45.png
"""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

from .contour import draw_corners, rectify
from .run import load_upright

HEIGHT = 1400      # both panels are scaled to this height
GAP = 220          # space between panels for the arrow
PAD = 60
LABEL_H = 110
BG = (255, 255, 255)


def crop_to_page(img: np.ndarray, corners: np.ndarray, margin: float = 0.06) -> np.ndarray:
    x0, y0 = corners.min(axis=0)
    x1, y1 = corners.max(axis=0)
    mx, my = (x1 - x0) * margin, (y1 - y0) * margin
    h, w = img.shape[:2]
    return img[max(0, int(y0 - my)):min(h, int(y1 + my)), max(0, int(x0 - mx)):min(w, int(x1 + mx))]


def fit_height(img: np.ndarray, h: int) -> np.ndarray:
    return cv2.resize(img, (round(img.shape[1] * h / img.shape[0]), h), interpolation=cv2.INTER_AREA)


def label(canvas: np.ndarray, text: str, cx: int, y: int) -> None:
    font, scale, thick = cv2.FONT_HERSHEY_SIMPLEX, 1.6, 3
    (tw, _), _ = cv2.getTextSize(text, font, scale, thick)
    cv2.putText(canvas, text, (cx - tw // 2, y), font, scale, (30, 30, 30), thick, cv2.LINE_AA)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", type=Path, required=True, help="tilted photo, e.g. data/images/p01_persp_3.jpg")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--left", default="Input (45 deg tilt)")
    ap.add_argument("--right", default="Rectified (Method A)")
    args = ap.parse_args(argv)

    img = load_upright(args.image)
    rec = rectify(img)
    if not rec.found:
        print("ERROR: no corners found in this image")
        return 1
    left = fit_height(crop_to_page(draw_corners(img, rec.corners), rec.corners), HEIGHT)
    right = fit_height(rec.image, HEIGHT)
    cv2.rectangle(right, (0, 0), (right.shape[1] - 1, right.shape[0] - 1), (160, 160, 160), 3)

    W = PAD + left.shape[1] + GAP + right.shape[1] + PAD
    H = PAD + HEIGHT + LABEL_H
    canvas = np.full((H, W, 3), BG, np.uint8)
    xl, xr = PAD, PAD + left.shape[1] + GAP
    canvas[PAD:PAD + HEIGHT, xl:xl + left.shape[1]] = left
    canvas[PAD:PAD + HEIGHT, xr:xr + right.shape[1]] = right
    ya = PAD + HEIGHT // 2
    cv2.arrowedLine(canvas, (xl + left.shape[1] + 40, ya), (xr - 40, ya), (40, 90, 220), 12,
                    cv2.LINE_AA, tipLength=0.35)
    label(canvas, args.left, xl + left.shape[1] // 2, PAD + HEIGHT + 80)
    label(canvas, args.right, xr + right.shape[1] // 2, PAD + HEIGHT + 80)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(args.out), canvas)
    print(f"OK: {args.out} ({W}x{H})")
    return 0


if __name__ == "__main__":
    sys.exit(main())