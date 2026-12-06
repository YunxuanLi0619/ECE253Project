"""Score the shadow methods on the own-capture data: OCR of each photo before vs. after.

  python -m shadow.run --csv data/meta.csv --images data/images --pdfs data/pdfs --out results/shadow

For every shadow row (and every clean row, as the reference), OCR the photo as shot (P0) and
the output of each method in shadow.methods.METHODS with the fixed Tesseract config, and score
against the page's PDF text with the shared normalization and CER/WER (ADR-0001). Images run in
parallel, one Tesseract thread each. Writes results.csv and summary.md (test split first; the
tuning split is where shadow.tune picked the parameters)."""
import argparse
import csv
import os
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

import cv2

from eval.dataset import image_path, page_label, read_rows
from eval.groundtruth import pdf_ground_truth
from eval.metrics import score
from eval.normalize import normalize
from eval.ocr import ocr_image
from perspective.run import load_upright

from .methods import METHODS, adaptive_params, on_page, page_mask

CONDITIONS = ("clean", "shadow")
JOBS = min(8, os.cpu_count() or 1)   # each worker holds a 24 MP photo plus one Tesseract process

# One variant = (label, method name in METHODS, keyword arguments, run on the page only).
# "page" variants see only the page found by the perspective corner finder (desk replaced by
# paper tone); A+ and A+ text-scaled do that themselves.
Variant = tuple[str, str, dict, bool]
DEFAULT_VARIANTS: list[Variant] = (
    [(m, m, {}, False) for m in ("P0", "A", "A-gray", "B")]
    + [(f"{m} page", m, {}, True) for m in ("P0", "A-gray", "B")]
    + [(m, m, {}, False) for m in ("A+", "A+ text-scaled")])


def load_rows(csv_path: Path, images: Path, pdfs: Path, conditions=CONDITIONS, split: str | None = None):
    """CSV rows of the wanted conditions whose photo exists, and the normalized GT per page."""
    _, rows = read_rows(csv_path)
    rows = [r for r in rows if r["condition"] in conditions and image_path(images, r["filename"]).is_file()
            and (split is None or r["split"] == split)]
    gts: dict[str, str] = {}
    for r in rows:
        label = page_label(r["page_id"])
        if label not in gts:
            gts[label] = normalize(pdf_ground_truth(pdfs / r["pdf_file"], int(r["pdf_page"])))
    return rows, gts


def bag_of_words_error(reference: str, hypothesis: str) -> float:
    """1 - F1 of the word multisets: a reading-order-free check next to CER/WER. Receipts and
    tables have a price/cell column that pdftotext and Tesseract may emit in different orders,
    which CER counts as errors even when every word is read right. Supplementary only."""
    ref, hyp = Counter(reference.split()), Counter(hypothesis.split())
    hits = sum((ref & hyp).values())
    if not hits:
        return 1.0
    p, r = hits / sum(hyp.values()), hits / sum(ref.values())
    return 1 - 2 * p * r / (p + r)


def _score_photo(task) -> list[dict]:
    path, variants, gt = task
    img = load_upright(path)
    mask = page_mask(img)
    text_h, kernel, window = adaptive_params(img, mask=mask)
    out = []
    with tempfile.TemporaryDirectory(prefix="shadow_") as tmp:
        for label, method, kwargs, page_only in variants:
            png = Path(tmp) / "x.png"
            res = on_page(METHODS[method], img, mask if page_only else None, **kwargs)
            cv2.imwrite(str(png), res, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            hyp = normalize(ocr_image(png))
            s = score(gt, hyp)
            out.append({"variant": label, "cer": round(s.cer, 4), "wer": round(s.wer, 4),
                        "bag_err": round(bag_of_words_error(gt, hyp), 4),
                        "page_found": mask is not None, "text_h": round(text_h, 1),
                        "adaptive_kernel": kernel, "adaptive_window": window})
    return out


def evaluate(rows: list[dict], gts: dict[str, str], images: Path, variants: list[Variant],
             jobs: int = JOBS, verbose: bool = True) -> list[dict]:
    """OCR every (row, variant) pair; one result dict per pair, row metadata included."""
    os.environ["OMP_THREAD_LIMIT"] = "1"   # inherited by the workers' Tesseract processes
    tasks = [(image_path(images, r["filename"]), variants, gts[page_label(r["page_id"])]) for r in rows]
    results = []
    with ProcessPoolExecutor(jobs) as pool:
        for r, scored in zip(rows, pool.map(_score_photo, tasks)):
            meta = {"filename": r["filename"], "page": page_label(r["page_id"]), "doc_type": r["doc_type"],
                    "split": r["split"], "condition": r["condition"], "shadow_type": r["shadow_type"]}
            results += [{**meta, **s} for s in scored]
            if verbose:
                cells = "  ".join(f"{s['variant']} {100 * s['cer']:5.1f}%" for s in scored)
                print(f"{r['filename']:<20} CER  {cells}", flush=True)
    return results


def by_condition(res: dict) -> list[str]:
    if res["condition"] == "clean":
        return ["clean"]
    return [f"shadow ({res['shadow_type'] or '?'})", "shadow (all)"]


def by_doc_type(res: dict) -> list[str]:
    return [f"shadow, {res['doc_type']}"] if res["condition"] == "shadow" else []


def table(results: list[dict], variants: list[str], head: str, keys, cell) -> list[str]:
    groups = defaultdict(list)
    for x in results:
        for k in keys(x):
            groups[k].append(x)
    lines = [f"| {head} | images | " + " | ".join(variants) + " |", "|---" * (len(variants) + 2) + "|"]
    for key in sorted(groups, key=lambda k: (k != "clean", k.endswith("(all)"), k)):
        g = groups[key]
        n = len({x["filename"] for x in g})
        lines.append(f"| {key} | {n} | " + " | ".join(cell([x for x in g if x["variant"] == v]) for v in variants) + " |")
    return lines


def cer_wer(g: list[dict]) -> str:
    return f"{100 * mean(x['cer'] for x in g):.1f} / {100 * mean(x['wer'] for x in g):.1f}"


def bag(g: list[dict]) -> str:
    return f"{100 * mean(x['bag_err'] for x in g):.1f}"


def write_outputs(results: list[dict], out: Path, title: str) -> str:
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    variants = list(dict.fromkeys(x["variant"] for x in results))
    test = [x for x in results if x["split"] == "test"]
    tuning = [x for x in results if x["split"] == "tuning"]
    lines = [f"# {title}", "",
             "Cells: mean CER / mean WER in %. \"page\" = only the page found by the perspective corner",
             "finder is kept (desk replaced by paper tone). A+ = A on the page only (improved version);",
             "A+ text-scaled = A+ with kernel and window scaled to the measured text height (ablation).", ""]
    if test:
        lines += ["## Test split", ""] + table(test, variants, "test", by_condition, cer_wer) + [""]
        lines += table(test, variants, "test", by_doc_type, cer_wer) + [""]
        lines += ["Reading-order-free word error, 1 - F1 of the word multisets, in % (supplementary;",
                  "receipts and tables lose CER to column order, not to misread words):", ""]
        lines += table(test, variants, "test", by_doc_type, bag) + [""]
    if tuning:
        lines += ["## Tuning split (parameters were picked here)", ""]
        lines += table(tuning, variants, "tuning", by_condition, cer_wer) + [""]
    text = "\n".join(lines)
    (out / "summary.md").write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--pdfs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=JOBS)
    args = ap.parse_args(argv)

    rows, gts = load_rows(args.csv, args.images, args.pdfs)
    if not rows:
        print(f"ERROR: no clean/shadow images from {args.csv} found in {args.images}")
        return 1
    print(f"{len(rows)} photos x {len(DEFAULT_VARIANTS)} variants, {args.jobs} workers")
    results = evaluate(rows, gts, args.images, DEFAULT_VARIANTS, args.jobs)
    print("\n" + write_outputs(results, args.out, "Shadow removal: OCR before vs. after"))
    print(f"OK: results.csv and summary.md written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
