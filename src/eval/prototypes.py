"""Stage 2 prototypes on the own-capture photos: process each image of a method's target condition,
OCR it with the fixed protocol (ADR-0001) and compare with its P0 (unprocessed) CER.

  python -m eval.prototypes --method shadow --csv meta.csv --images IMG_DIR --pdfs PDF_DIR \
      --gt GT_DIR --p0 results/stage1-baseline/p0_results.json --out results/stage2

Methods (target condition): shadow = background division + Sauvola (shadow),
persp = contour corners + homography (persp), wiener = cepstrum PSF + Wiener (blur)."""
import argparse
import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common.image import load_gray, save
from .baseline import _page_ground_truths
from .dataset import image_paths, page_label, read_rows
from .metrics import score
from .normalize import normalize
from .ocr import OCR_CONFIG, ocr_image, tesseract_version

TARGET = {"shadow": "shadow", "persp": "persp", "wiener": "blur"}


def process(method: str, gray, params: dict):
    """(processed image, info dict)."""
    if method == "shadow":
        from shadow.background_division import remove_shadow
        return remove_shadow(gray, **params), {}
    if method == "persp":
        from perspective.contour_homography import rectify
        res = rectify(gray)
        return res.image, {"corners_found": res.found}
    if method == "wiener":
        from deblur.psf_estimate import estimate_motion
        from deblur.wiener import motion_psf, wiener
        length, angle = estimate_motion(gray)
        k = params.get("k", 0.02)  # tuned on the tuning-set blur images (stage 2)
        return wiener(gray, motion_psf(length, angle), k=k), {"psf_length": round(length, 1),
                                                               "psf_angle": round(angle, 1)}
    raise ValueError(method)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--method", choices=sorted(TARGET), required=True)
    ap.add_argument("--csv", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--pdfs", type=Path, required=True)
    ap.add_argument("--gt", type=Path, help="reviewed ground-truth directory (ADR-0003)")
    ap.add_argument("--p0", type=Path, required=True, help="p0_results.json of the stage-1 baseline")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--conditions", nargs="+", help="conditions to process (default: the method's target)")
    ap.add_argument("--params", default="{}", help="JSON of method parameters")
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args(argv)

    _, rows = read_rows(args.csv)
    conds = args.conditions or [TARGET[args.method]]
    rows = [r for r in rows if r["condition"].strip() in conds]
    paths = image_paths(args.images)
    gts = _page_ground_truths(rows, args.pdfs, args.gt)
    p0 = json.loads(args.p0.read_text(encoding="utf-8"))["images"]
    params = json.loads(args.params)
    out_dir = args.out / args.method
    img_dir = out_dir / "images"

    def one(r: dict) -> dict:
        name = r["filename"]
        img, info = process(args.method, load_gray(paths[name]), params)
        dest = img_dir / (Path(name).stem + ".png")
        save(dest, img)
        s = score(gts[page_label(r["page_id"])], normalize(ocr_image(dest)))
        return {"filename": name, "page_id": page_label(r["page_id"]), "doc_type": r["doc_type"].strip(),
                "condition": r["condition"].strip(), "split": r["split"].strip(),
                "p0_cer": p0[name]["cer"], "cer": s.cer, "wer": s.wer, **info}

    with ThreadPoolExecutor(args.workers) as ex:
        recs = list(ex.map(one, rows))
    header = {"method": args.method, "params": params, "conditions": conds, "tesseract": tesseract_version(),
              "ocr_config": OCR_CONFIG}
    (out_dir / "results.json").write_text(json.dumps({"header": header, "images": recs}, indent=1), encoding="utf-8")
    (out_dir / "summary.md").write_text(render(header, recs), encoding="utf-8")
    print(render(header, recs))
    return 0


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def render(header: dict, recs: list[dict]) -> str:
    out = [f"# Prototype `{header['method']}` on {', '.join(header['conditions'])}", "",
           f"- params: {json.dumps(header['params'])}", f"- {header['tesseract']}, {header['ocr_config']}", "",
           "| Doc type | n | P0 CER (mean) | Processed CER (mean) | Median change (pts) | Images improved |",
           "|---|---|---|---|---|---|"]
    types = sorted({r["doc_type"] for r in recs}, key=["paper", "book", "table", "receipt"].index)
    groups = {t: [r for r in recs if r["doc_type"] == t] for t in types}
    groups["all"] = recs
    groups["test split only"] = [r for r in recs if r["split"] == "test"]
    groups["test, excl. table/receipt"] = [r for r in recs if r["split"] == "test"
                                            and r["doc_type"] in ("paper", "book")]
    for t, rs in groups.items():
        if not rs:
            continue
        d = [r["cer"] - r["p0_cer"] for r in rs]
        better = sum(x < 0 for x in d)
        out.append(f"| {t} | {len(rs)} | {_pct(statistics.mean(r['p0_cer'] for r in rs))} | "
                   f"{_pct(statistics.mean(r['cer'] for r in rs))} | {100 * statistics.median(d):+.1f} | "
                   f"{better}/{len(rs)} |")
    if "corners_found" in recs[0]:
        found = sum(r["corners_found"] for r in recs)
        out += ["", f"Corner-detection success: {found}/{len(recs)}"]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.exit(main())
