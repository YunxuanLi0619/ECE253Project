"""Run preprocessing pipelines (sequences of registry steps) on own-capture photos and score the OCR.

  python -m eval.pipeline --pipelines '{"P1": ["wiener", "persp", "shadow"], ...}' \
      --conditions combo --csv meta.csv --images IMG --pdfs PDF --gt GT \
      --p0 results/stage1-baseline/p0_results.json --out results/stage5/order [--split tuning]

For each image all pipelines are run in one worker and shared prefixes are computed once (P1 and P2
both start with deblurring). Writes <out>/results.json ({header, images: [{filename, ..., p0_cer,
pipelines: {name: {cer, wer, info}}}]}) and <out>/summary.md. Processed images are written to a
temporary file for Tesseract and deleted, unless --keep-images."""
import argparse
import json
import statistics
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from common.image import load_gray, save
from pipeline.steps import run as run_step
from .baseline import _page_ground_truths
from .dataset import image_paths, page_label, read_rows
from .metrics import score
from .normalize import normalize
from .ocr import OCR_CONFIG, ocr_image, tesseract_version

TYPES = ["paper", "book", "table", "receipt"]


def run_pipelines(gray, pipelines: dict[str, list[str]]):
    """{name: (image, [info per step])}, computing each distinct prefix once."""
    cache: dict[tuple, tuple] = {(): (gray, [])}
    out = {}
    for name, steps in pipelines.items():
        key: tuple = ()
        for s in steps:
            nxt = key + (s,)
            if nxt not in cache:
                img, infos = cache[key]
                im2, info = run_step(s, img)
                cache[nxt] = (im2, infos + [info])
            key = nxt
        out[name] = cache[key]
    return out


_CTX: dict = {}


def _init(ctx: dict) -> None:
    import cv2
    cv2.setNumThreads(1)  # parallel workers: OpenCV's own thread pool would oversubscribe the CPU
    _CTX.update(ctx)


def _one(r: dict) -> dict:
    """One image, all pipelines (runs in a worker process: numpy FFTs hold the GIL, threads would serialize)."""
    c = _CTX
    pipelines = c["pipelines"]
    name = r["filename"]
    stem = Path(name).stem
    gt = c["gts"][page_label(r["page_id"])]
    rec = {"filename": name, "page_id": page_label(r["page_id"]), "doc_type": r["doc_type"].strip(),
           "condition": r["condition"].strip(), "split": r["split"].strip(),
           "p0_cer": c["p0"][name]["cer"], "p0_wer": c["p0"][name]["wer"], "pipelines": {}}
    for pname, (img, infos) in run_pipelines(load_gray(c["paths"][name]), pipelines).items():
        if not pipelines[pname] or pipelines[pname] == ["none"]:
            rec["pipelines"][pname] = {"cer": rec["p0_cer"], "wer": rec["p0_wer"], "info": []}
            continue
        dest = (c["out"] / "images" / pname if c["keep"] else c["tmp"]) / f"{stem}__{pname}.png"
        save(dest, img)
        s = score(gt, normalize(ocr_image(dest)))
        if not c["keep"]:
            dest.unlink()
        rec["pipelines"][pname] = {"cer": s.cer, "wer": s.wer, "info": infos}
    print(f"[{time.time() - c['t0']:6.0f}s] {name}", flush=True)
    return rec


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pipelines", required=True, help="JSON {name: [step, ...]} or @file.json")
    ap.add_argument("--conditions", nargs="+", required=True)
    ap.add_argument("--split", choices=["tuning", "test", "all"], default="all")
    ap.add_argument("--doc-types", nargs="+", default=TYPES)
    ap.add_argument("--csv", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--pdfs", type=Path, required=True)
    ap.add_argument("--gt", type=Path)
    ap.add_argument("--p0", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--keep-images", action="store_true")
    args = ap.parse_args(argv)

    spec = args.pipelines
    pipelines = json.loads(Path(spec[1:]).read_text() if spec.startswith("@") else spec)
    _, rows = read_rows(args.csv)
    rows = [r for r in rows if r["condition"].strip() in args.conditions
            and r["doc_type"].strip() in args.doc_types
            and (args.split == "all" or r["split"].strip() == args.split)]
    paths = image_paths(args.images)
    gts = _page_ground_truths(rows, args.pdfs, args.gt)
    p0 = json.loads(args.p0.read_text(encoding="utf-8"))["images"]
    args.out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="pipe_", dir=args.out))
    t0 = time.time()

    ctx = {"pipelines": pipelines, "paths": paths, "gts": gts, "p0": p0, "out": args.out,
           "keep": args.keep_images, "tmp": tmp, "t0": t0}
    with ProcessPoolExecutor(args.workers, initializer=_init, initargs=(ctx,)) as ex:
        recs = list(ex.map(_one, rows))
    tmp.rmdir()
    header = {"pipelines": pipelines, "conditions": args.conditions, "split": args.split,
              "tesseract": tesseract_version(), "ocr_config": OCR_CONFIG}
    (args.out / "results.json").write_text(json.dumps({"header": header, "images": recs}, indent=1), encoding="utf-8")
    md = render(header, recs)
    (args.out / "summary.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


def groups(recs: list[dict]) -> dict[str, list[dict]]:
    g = {t: [r for r in recs if r["doc_type"] == t] for t in TYPES}
    g["paper+book"] = [r for r in recs if r["doc_type"] in ("paper", "book")]
    g["all"] = recs
    return {k: v for k, v in g.items() if v}


def render(header: dict, recs: list[dict]) -> str:
    names = list(header["pipelines"])
    out = [f"# Pipelines on {', '.join(header['conditions'])} (split: {header['split']})", "",
           f"- {header['tesseract']}, {header['ocr_config']}", ""]
    for n in names:
        out.append(f"- **{n}**: {' → '.join(header['pipelines'][n]) or 'no processing'}")
    out += ["", "Mean CER (images improved vs P0 / n)", "",
            "| Group | n | P0 | " + " | ".join(names) + " |", "|---|---|---|" + "---|" * len(names)]
    for g, rs in groups(recs).items():
        cells = []
        for n in names:
            c = [r["pipelines"][n]["cer"] for r in rs]
            better = sum(r["pipelines"][n]["cer"] < r["p0_cer"] for r in rs)
            cells.append(f"{100 * statistics.mean(c):.1f}% ({better})")
        out.append(f"| {g} | {len(rs)} | {100 * statistics.mean(r['p0_cer'] for r in rs):.1f}% | " + " | ".join(cells) + " |")
    out += ["", "Mean WER", "", "| Group | P0 | " + " | ".join(names) + " |", "|---|---|" + "---|" * len(names)]
    for g, rs in groups(recs).items():
        out.append(f"| {g} | {100 * statistics.mean(r['p0_wer'] for r in rs):.1f}% | " +
                   " | ".join(f"{100 * statistics.mean(r['pipelines'][n]['wer'] for r in rs):.1f}%" for n in names) + " |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.exit(main())
