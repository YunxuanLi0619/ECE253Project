"""Synthetic experiments (stage 5): every method on digital originals degraded with known parameters.

  python -m synth.experiments --pdf DOC.pdf --pages 1 2 ... --gt-dir GT --out results/stage5/synth \
      [--sets shadow persp blur combo] [--deblur wiener] [--rectify persp_robust] [--deshadow shadow]

Sets (seed 253, per page):
  shadow  2 images (hard, soft)            CER; PSNR/SSIM of the gray outputs vs the digital original
  persp   3 images (top/bottom 0.85/0.7/0.55) CER; max corner error (px)
  blur    2 images (L = 9, 15; random angle) CER; PSNR/SSIM
  combo   2 images (hard+0.7+L9, soft+0.55+L13), shadow -> perspective -> blur
          P0..P6 with the estimated steps, oracle P1 (all steps from the known parameters) and P1 with
          exactly one estimated step (the other two oracle), to see which step loses most.
Writes <out>/<set>.json and <out>/summary.md."""
import argparse
import json
import statistics
import tempfile
import time
import zlib
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

from common.image import save
from eval.groundtruth import override_path, pdf_ground_truth
from eval.metrics import score
from eval.normalize import normalize
from eval.ocr import OCR_CONFIG, ocr_image, tesseract_version
from pipeline.steps import run as run_step
from .generate import degrade, oracle_deblur, oracle_deshadow, oracle_rectify
from .wiener_check import render

ORDERS = {"P1": ("deblur", "rectify", "deshadow"), "P2": ("deblur", "deshadow", "rectify"),
          "P3": ("rectify", "deblur", "deshadow"), "P4": ("rectify", "deshadow", "deblur"),
          "P5": ("deshadow", "deblur", "rectify"), "P6": ("deshadow", "rectify", "deblur")}
ORACLE = {"deblur": oracle_deblur, "rectify": oracle_rectify, "deshadow": oracle_deshadow}

SHADOW_METHODS = ["shadow", 'shadow{"binarize": false}', "shadow_adaptive", 'shadow_adaptive{"binarize": false}',
                  "homomorphic", 'homomorphic{"binarize": false}', "ssr", 'ssr{"binarize": false}',
                  "msr", 'msr{"binarize": false}']
PERSP_METHODS = ["persp", "persp_hough", "persp_robust"]
BLUR_METHODS = ['wiener{"k": 0.02}', 'wiener{"k": 0.005}', 'rl{"iterations": 10}', "wiener_adaptive"]


def variants(set_name: str) -> list[dict]:
    if set_name == "shadow":
        return [{"shadow": "hard"}, {"shadow": "soft"}]
    if set_name == "persp":
        return [{"shrink": s} for s in (0.85, 0.7, 0.55)]
    if set_name == "blur":
        return [{"blur": (9, None)}, {"blur": (15, None)}]
    return [{"shadow": "hard", "shrink": 0.7, "blur": (9, None)}, {"shadow": "soft", "shrink": 0.55, "blur": (13, None)}]


_G: dict = {}


def ocr_cer(img, gt, tag):
    path = _G["tmp"] / f"{tag}.png"
    save(path, img)
    c = score(gt, normalize(ocr_image(path)))
    path.unlink()
    return c.cer, c.wer


def _job(j):
    import cv2
    cv2.setNumThreads(1)  # parallel workers: OpenCV's own thread pool would oversubscribe the CPU
    set_name, label, vi, var = j
    rng = np.random.default_rng(zlib.crc32(f"{set_name}{label}{vi}".encode()) + 253)
    v = dict(var)
    if "blur" in v:
        v["blur"] = (v["blur"][0], float(rng.uniform(0, 180)))
    d = degrade(_G["origs"][label], rng, shadow=v.get("shadow"), shrink=v.get("shrink"), blur=v.get("blur"))
    gt, orig = _G["gts"][label], _G["origs"][label]
    est = _G["est"]
    tag = f"{set_name}_{label}_{vi}"
    rec = {"page": label, "variant": vi, "params": d.params, "methods": {}}
    cer, wer = ocr_cer(d.image, gt, tag + "_in")
    rec["methods"]["none"] = {"cer": cer, "wer": wer}
    if set_name in ("shadow", "blur"):
        rec["methods"]["none"].update(psnr=peak_signal_noise_ratio(orig, d.image),
                                      ssim=structural_similarity(orig, d.image))
    if set_name == "shadow":
        outs = {m: run_step(m, d.image)[0] for m in SHADOW_METHODS}
        outs["oracle"] = oracle_deshadow(d.image, d)
    elif set_name == "blur":
        outs = {m: run_step(m, d.image)[0] for m in BLUR_METHODS}
        outs["oracle"] = oracle_deblur(d.image, d)
    elif set_name == "persp":
        outs = {}
        for m in PERSP_METHODS:
            img, info = run_step(m, d.image)
            outs[m] = img
            rec["methods"][m] = {"found": info.get("corners_found", False)}
        from perspective.contour_homography import find_page
        from perspective.hough_ransac import find_page_hough
        from perspective.robust import find_page_robust
        for m, fn in (("persp", lambda g: find_page(g)), ("persp_hough", lambda g: find_page_hough(g)[0]),
                      ("persp_robust", lambda g: find_page_robust(g)[0])):
            c = fn(d.image)
            rec["methods"][m]["corner_err"] = None if c is None else \
                float(np.abs(c - np.array(d.params["corners"])).max())
        outs["oracle"] = oracle_rectify(d.image, d)
    else:  # combo
        outs, cache = {}, {}
        def chain(names):  # names: tuple of (kind, 'est'|'oracle')
            key = ()
            img = d.image
            for kind, mode in names:
                key = key + ((kind, mode),)
                if key not in cache:
                    cache[key] = ORACLE[kind](img, d) if mode == "oracle" else run_step(est[kind], img)[0]
                img = cache[key]
            return img
        for pn, order in ORDERS.items():
            outs[pn] = chain(tuple((k, "est") for k in order))
        p1 = ORDERS["P1"]
        outs["P1_oracle"] = chain(tuple((k, "oracle") for k in p1))
        for kind in p1:
            outs[f"P1_est_{kind}_only"] = chain(tuple((k, "est" if k == kind else "oracle") for k in p1))
    for m, img in outs.items():
        cer, wer = ocr_cer(img, gt, f"{tag}_{m.replace('{', '').replace('}', '').replace(chr(34), '').replace(' ', '').replace(':', '')}")
        r = rec["methods"].setdefault(m, {})
        r.update(cer=cer, wer=wer)
        if set_name in ("shadow", "blur") and img.shape == orig.shape:
            r.update(psnr=peak_signal_noise_ratio(orig, img), ssim=structural_similarity(orig, img))
    print(f"[{time.time() - _G["t0"]:5.0f}s] {tag}", flush=True)
    return rec



def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", type=Path, required=True)
    ap.add_argument("--pages", type=int, nargs="+", required=True)
    ap.add_argument("--gt-dir", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--sets", nargs="+", default=["shadow", "persp", "blur", "combo"])
    ap.add_argument("--deblur", default='wiener{"k": 0.02}')
    ap.add_argument("--rectify", default="persp_robust")
    ap.add_argument("--deshadow", default="shadow")
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="synth_", dir=args.out))
    est = {"deblur": args.deblur, "rectify": args.rectify, "deshadow": args.deshadow}

    gts, origs = {}, {}
    for p in args.pages:
        label = f"p{p:02d}"
        reviewed = override_path(args.gt_dir, label)
        gts[label] = normalize(reviewed.read_text() if reviewed else pdf_ground_truth(args.pdf, p))
        origs[label] = render(args.pdf, p, args.dpi)
    _G.update(gts=gts, origs=origs, est=est, tmp=tmp, t0=time.time())

    header = {"pdf": args.pdf.name, "pages": args.pages, "dpi": args.dpi, "steps": est,
              "tesseract": tesseract_version(), "ocr_config": OCR_CONFIG, "seed": 253}
    for set_name in args.sets:
        jobs = [(set_name, f"p{p:02d}", vi, var) for p in args.pages for vi, var in enumerate(variants(set_name))]
        # fork: workers inherit the rendered originals in _G; numpy FFTs hold the GIL, so threads would serialize
        with ProcessPoolExecutor(args.workers, mp_context=mp.get_context("fork")) as ex:
            recs = list(ex.map(_job, jobs))
        (args.out / f"{set_name}.json").write_text(json.dumps({"header": header, "images": recs}, indent=1))
    tmp.rmdir()
    (args.out / "summary.md").write_text(summarize(args.out))
    print(summarize(args.out))


def _is_text_page(label: str) -> bool:
    """Paper and book pages of the photographed set (p01-p19); tables and receipts are p23 and up."""
    return int(label[1:]) < 23


def summarize(out: Path) -> str:
    lines = ["# Synthetic experiments", "", "CER/WER columns: paper+book pages; `all` = every page.", ""]
    for set_name in ("shadow", "persp", "blur", "combo"):
        f = out / f"{set_name}.json"
        if not f.exists():
            continue
        data = json.loads(f.read_text())
        recs = data["images"]
        methods = list(recs[0]["methods"])
        text = [r for r in recs if _is_text_page(r["page"])]
        lines += [f"## {set_name} (paper+book n = {len(text)}, all n = {len(recs)})", "",
                  "| Method | CER | WER | CER all | PSNR | SSIM | extra |", "|---|---|---|---|---|---|---|"]
        for m in methods:
            rs_all = [r["methods"][m] for r in recs]
            rs = [r["methods"][m] for r in text]
            def mean(key):
                v = [x[key] for x in rs if x.get(key) is not None]
                return statistics.mean(v) if v else None
            extra = ""
            if set_name == "persp" and m in ("persp", "persp_hough", "persp_robust"):
                errs = [x.get("corner_err") for x in rs_all]
                ok = sum(e is not None and e < 20 for e in errs)  # over all pages
                med = statistics.median([e for e in errs if e is not None]) if any(e is not None for e in errs) else None
                extra = f"corners within 20 px: {ok}/{len(rs_all)}; median err {med:.1f}px" if med is not None else "none found"
            c, w, p, s = mean("cer"), mean("wer"), mean("psnr"), mean("ssim")
            ca = statistics.mean(x["cer"] for x in rs_all)
            lines.append(f"| {m} | {100 * c:.1f}% | {100 * w:.1f}% | {100 * ca:.1f}% | {'' if p is None else f'{p:.2f}'} | "
                         f"{'' if s is None else f'{s:.3f}'} | {extra} |")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
