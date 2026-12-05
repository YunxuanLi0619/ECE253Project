"""Score Method A on the own-capture data: OCR before vs. after rectification.

  python -m perspective.run --csv data/meta_persp.csv --images data/images --pdfs data/pdfs --out results/persp_A

For every persp row (and every clean row, as the reference), OCR the photo as shot and the
rectified page with the fixed Tesseract config, and score both against the page's PDF text with
the shared normalization and CER/WER (ADR-0001). Writes results.csv, summary.md, the rectified
pages and corner overlays to --out."""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

import cv2
import numpy as np
from PIL import Image, ImageOps

from eval.dataset import image_path, page_label, read_rows
from eval.groundtruth import pdf_ground_truth
from eval.metrics import score
from eval.normalize import normalize
from eval.ocr import ocr_image

from .contour import draw_corners, rectify

CONDITIONS = ("clean", "persp")


def load_upright(path: Path) -> np.ndarray:
    """Read a photo as BGR, turned upright by its EXIF orientation tag."""
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--pdfs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    _, rows = read_rows(args.csv)
    rows = [r for r in rows if r["condition"] in CONDITIONS and image_path(args.images, r["filename"]).is_file()]
    if not rows:
        print(f"ERROR: no clean/persp images from {args.csv} found in {args.images}")
        return 1
    (args.out / "rectified").mkdir(parents=True, exist_ok=True)
    (args.out / "corners").mkdir(parents=True, exist_ok=True)

    gts: dict[str, str] = {}
    results = []
    for r in rows:
        label = page_label(r["page_id"])
        if label not in gts:
            gts[label] = normalize(pdf_ground_truth(args.pdfs / r["pdf_file"], int(r["pdf_page"])))
        gt = gts[label]

        img = load_upright(image_path(args.images, r["filename"]))
        stem = Path(r["filename"]).stem
        before_png = args.out / "rectified" / f"{stem}_input.png"
        cv2.imwrite(str(before_png), img)
        before = score(gt, normalize(ocr_image(before_png)))
        before_png.unlink()

        rec = rectify(img)
        rec_png = args.out / "rectified" / f"{stem}_A.png"
        cv2.imwrite(str(rec_png), rec.image)
        cv2.imwrite(str(args.out / "corners" / f"{stem}_corners.jpg"), draw_corners(img, rec.corners))
        after = score(gt, normalize(ocr_image(rec_png)))

        res = {"filename": r["filename"], "page": label, "condition": r["condition"],
               "angle_deg": r["angle_deg"], "corners_found": rec.found,
               "cer_before": round(before.cer, 4), "cer_after": round(after.cer, 4),
               "wer_before": round(before.wer, 4), "wer_after": round(after.wer, 4)}
        results.append(res)
        print(f"{r['filename']:<20} corners={'yes' if rec.found else 'NO '}  "
              f"CER {100 * before.cer:5.1f}% -> {100 * after.cer:5.1f}%   "
              f"WER {100 * before.wer:5.1f}% -> {100 * after.wer:5.1f}%")

    with open(args.out / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)

    groups = defaultdict(list)
    for res in results:
        key = "clean" if res["condition"] == "clean" else f"persp {res['angle_deg']}°"
        groups[key].append(res)
    lines = ["# Perspective Method A: OCR before vs. after rectification", "",
             "| Condition | Images | Corners found | CER before | CER after | WER before | WER after |",
             "|---|---|---|---|---|---|---|"]
    for key in sorted(groups, key=lambda k: (k != "clean", k)):
        g = groups[key]
        lines.append(f"| {key} | {len(g)} | {sum(x['corners_found'] for x in g)}/{len(g)} | "
                     f"{100 * mean(x['cer_before'] for x in g):.1f}% | {100 * mean(x['cer_after'] for x in g):.1f}% | "
                     f"{100 * mean(x['wer_before'] for x in g):.1f}% | {100 * mean(x['wer_after'] for x in g):.1f}% |")
    (args.out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"\nOK: results.csv, summary.md, rectified/ and corners/ written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())