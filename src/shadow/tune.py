"""Parameter sweep for the improved version A+ on the tuning split's shadow photos.

  python -m shadow.tune --csv data/meta.csv --images data/images --pdfs data/pdfs --out results/shadow_tune

A+ (method A on the page only): closing kernel x Sauvola window in pixels, one setting for every
photo. A+ text-scaled: the same two as multiples of the text height measured on each photo.
Each setting is scored by mean CER over the tuning split's shadow photos; the best fixed sizes
are copied into KERNEL / WINDOW and the best multiples into KERNEL_PER_TEXT / WINDOW_PER_TEXT in
shadow/methods.py (A on the whole photo uses the same KERNEL / WINDOW), and shadow.run then
reports the test split with them."""
import argparse
import csv
import sys
from pathlib import Path
from statistics import mean

from .run import JOBS, evaluate, load_rows

KERNELS = (51, 101, 151, 201)
WINDOWS = (31, 61, 91)
KERNEL_PER_TEXT = (2.0, 3.0, 4.0, 6.0)
WINDOW_PER_TEXT = (1.0, 2.0, 3.0)


def grid():
    """Both on the page only, so the sweep compares fixed pixels against text-scaled sizes."""
    fixed = [(f"A kernel={k} window={w}", "A+", {"kernel": k, "window": w}, False)
             for k in KERNELS for w in WINDOWS]
    adaptive = [(f"A+ kernel={a:g}h window={b:g}h", "A+ text-scaled",
                 {"kernel_per_text": a, "window_per_text": b}, False)
                for a in KERNEL_PER_TEXT for b in WINDOW_PER_TEXT]
    return [("P0", "P0", {}, False)] + fixed + adaptive


def table(means: dict[str, float], method: str, rows, cols, fmt) -> list[str]:
    lines = [f"| {method} kernel \\ window | " + " | ".join(fmt(c) for c in cols) + " |",
             "|---" * (len(cols) + 1) + "|"]
    for r in rows:
        key = lambda c: f"{method} kernel={fmt(r)} window={fmt(c)}"
        lines.append(f"| {fmt(r)} | " + " | ".join(f"{100 * means[key(c)]:.1f}%" for c in cols) + " |")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--pdfs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=JOBS)
    args = ap.parse_args(argv)

    rows, gts = load_rows(args.csv, args.images, args.pdfs, conditions=("shadow",), split="tuning")
    if not rows:
        print(f"ERROR: no tuning-split shadow images from {args.csv} found in {args.images}")
        return 1
    variants = grid()
    print(f"{len(rows)} tuning photos x {len(variants)} settings, {args.jobs} workers")
    results = evaluate(rows, gts, args.images, variants, args.jobs, verbose=False)

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "tune.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)

    means = {v: mean(x["cer"] for x in results if x["variant"] == v) for v, *_ in variants}
    best_a = min((v for v in means if v.startswith("A ")), key=means.get)
    best_ap = min((v for v in means if v.startswith("A+")), key=means.get)
    px = lambda x: f"{x:g}"
    hx = lambda x: f"{x:g}h"
    lines = [f"# Shadow parameter sweep: mean CER over {len(rows)} tuning-split shadow photos", "",
             f"P0 (no processing): {100 * means['P0']:.1f}%", "",
             "## A+ (A on the page): fixed kernel and window (pixels)", ""] + table(means, "A", KERNELS, WINDOWS, px) + [
             "", "## A+ text-scaled: kernel and window as multiples of the measured text height h", ""
             ] + table(means, "A+", KERNEL_PER_TEXT, WINDOW_PER_TEXT, hx) + [
             "", f"Best fixed: {best_a} ({100 * means[best_a]:.1f}%)",
             f"Best text-scaled: {best_ap} ({100 * means[best_ap]:.1f}%)", ""]
    text = "\n".join(lines)
    (args.out / "tune.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
