"""Synthetic perspective captures from a PDF page (known tilt, no printer needed).

  python -m synth.perspective --pdf data/pdfs/paper1.pdf --pages 1 2 --out data/images

Each listed PDF page becomes pNN_clean_1.jpg (flat, straight down) and pNN_persp_1/2/3.jpg
(tilted 15/30/45 degrees), where NN is the page's position in --pages, so the files line up
with a page list whose page_id 1, 2, ... point at those PDF pages. The page is rendered with
pdftoppm, placed on a dark tabletop, and projected through a pinhole camera rotated about the
page's horizontal axis; mild blur, sensor noise and JPEG compression are added."""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

CANVAS_W, CANVAS_H = 3024, 4032   # 12 MP portrait phone frame
RENDER_DPI = 200
TILTS = (15, 30, 45)              # degrees, persp_1/2/3
CAM_DIST = 1.6                    # camera distance in page heights (~ phone main-camera FOV)
MARGIN = 0.07                     # fraction of the frame left around the page
SEED = 253


def render_page(pdf: Path, page: int) -> np.ndarray:
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "page"
        subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(RENDER_DPI),
                        "-png", "-singlefile", str(pdf), str(prefix)], check=True)
        img = cv2.imread(str(prefix.with_suffix(".png")))
    if img is None:
        raise RuntimeError(f"could not render page {page} of {pdf}")
    return img


def projected_corners(w: int, h: int, tilt_deg: float) -> np.ndarray:
    """Image positions of the page corners for a camera tilted by tilt_deg, fitted to the frame."""
    t = np.radians(tilt_deg)
    X = np.array([-w / 2, w / 2, w / 2, -w / 2], dtype=float)
    Y = np.array([-h / 2, -h / 2, h / 2, h / 2], dtype=float)   # top edge first; +Y toward viewer
    Yr, Zr = Y * np.cos(t), -Y * np.sin(t)                      # rotate the page about its x-axis
    D = CAM_DIST * h
    u, v = D * X / (D + Zr), D * Yr / (D + Zr)                  # pinhole projection, f = D
    pts = np.stack([u, v], axis=1)
    pts -= pts.min(axis=0)
    span = pts.max(axis=0)
    k = min(CANVAS_W * (1 - 2 * MARGIN) / span[0], CANVAS_H * (1 - 2 * MARGIN) / span[1])
    pts *= k
    pts += (np.array([CANVAS_W, CANVAS_H]) - pts.max(axis=0)) / 2
    return pts.astype(np.float32)


def shoot(page: np.ndarray, tilt_deg: float, rng: np.random.Generator) -> np.ndarray:
    h, w = page.shape[:2]
    src = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    H = cv2.getPerspectiveTransform(src, projected_corners(w, h, tilt_deg))
    warped = cv2.warpPerspective(page, H, (CANVAS_W, CANVAS_H), flags=cv2.INTER_LINEAR)
    mask = cv2.warpPerspective(np.full((h, w), 255, np.uint8), H, (CANVAS_W, CANVAS_H)) > 0

    yy = np.linspace(0, 1, CANVAS_H)[:, None, None]
    table = (np.array([38, 32, 28]) + 12 * yy) * np.ones((1, CANVAS_W, 1))   # dark tablecloth
    out = np.where(mask[..., None], warped.astype(float), table)
    out = cv2.GaussianBlur(out, (0, 0), 0.8)                                  # lens softness
    out += rng.normal(0, 4, out.shape)                                        # sensor noise
    return np.clip(out, 0, 255).astype(np.uint8)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdf", type=Path, required=True)
    ap.add_argument("--pages", type=int, nargs="+", required=True, help="1-based PDF page numbers")
    ap.add_argument("--out", type=Path, required=True, help="image directory, e.g. data/images")
    args = ap.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    for i, pdf_page in enumerate(args.pages, start=1):
        page = render_page(args.pdf, pdf_page)
        shots = [("clean_1", 0)] + [(f"persp_{n}", t) for n, t in enumerate(TILTS, start=1)]
        for name, tilt in shots:
            path = args.out / f"p{i:02d}_{name}.jpg"
            cv2.imwrite(str(path), shoot(page, tilt, rng), [cv2.IMWRITE_JPEG_QUALITY, 90])
            print(f"{path}  (PDF page {pdf_page}, tilt {tilt} deg)")
    print(f"OK: {4 * len(args.pages)} synthetic images written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())