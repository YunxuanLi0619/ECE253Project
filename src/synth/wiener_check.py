"""Validate Wiener on synthetic blur with a known PSF (stage 2).

Digital originals are rendered from the PDF (pdftoppm, grayscale). Each is blurred with a linear motion
PSF of known length/angle plus Gaussian noise; Wiener restores it with (a) the true PSF and (b) the
blind cepstrum estimate. CER (ADR-0001), PSNR and SSIM against the digital original are recorded.

  python -m synth.wiener_check --pdf DOC.pdf --pages 1 13 --gt-dir GT --out results/stage2/synth_wiener"""
import argparse
import json
import subprocess
import tempfile
from itertools import product
from pathlib import Path

import numpy as np
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

from common.image import save, to_uint8
from deblur.psf_estimate import estimate_motion
from deblur.wiener import blur, motion_psf, wiener
from eval.groundtruth import override_path, pdf_ground_truth
from eval.metrics import score
from eval.normalize import normalize
from eval.ocr import OCR_CONFIG, ocr_image, tesseract_version

SEED = 253


def render(pdf: Path, page: int, dpi: int) -> np.ndarray:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "pg"
        subprocess.run(["pdftoppm", "-gray", "-r", str(dpi), "-f", str(page), "-l", str(page), "-singlefile",
                        "-png", str(pdf), str(base)], check=True)
        import cv2
        return cv2.imread(str(base) + ".png", cv2.IMREAD_GRAYSCALE)


def cer_of(img: np.ndarray, gt: str, path: Path) -> float:
    save(path, img)
    return score(gt, normalize(ocr_image(path))).cer


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", type=Path, required=True)
    ap.add_argument("--pages", type=int, nargs="+", required=True)
    ap.add_argument("--gt-dir", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--lengths", type=int, nargs="+", default=[9, 15, 25])
    ap.add_argument("--angles", type=float, nargs="+", default=[0, 30, 90])
    ap.add_argument("--noise", type=float, default=1.0, help="Gaussian noise sigma in gray levels")
    ap.add_argument("--ks", type=float, nargs="+", default=[0.001, 0.005, 0.02])
    args = ap.parse_args()
    rng = np.random.default_rng(SEED)
    args.out.mkdir(parents=True, exist_ok=True)
    recs = []
    for page in args.pages:
        label = f"p{page:02d}"
        reviewed = override_path(args.gt_dir, label)
        gt = normalize(reviewed.read_text() if reviewed else pdf_ground_truth(args.pdf, page))
        orig = render(args.pdf, page, args.dpi)
        base_cer = cer_of(orig, gt, args.out / f"{label}_original.png")
        for length, angle in product(args.lengths, args.angles):
            psf = motion_psf(length, angle)
            g = to_uint8(blur(orig, psf) + rng.normal(0, args.noise, orig.shape))
            tag = f"{label}_L{length}_A{int(angle)}"
            rec = {"page": label, "length": length, "angle": angle, "noise": args.noise,
                   "original_cer": base_cer, "blurred_cer": cer_of(g, gt, args.out / f"{tag}_blurred.png"),
                   "blurred_psnr": peak_signal_noise_ratio(orig, g), "blurred_ssim": structural_similarity(orig, g)}
            est_len, est_ang = estimate_motion(g)
            rec.update(est_length=round(est_len, 1), est_angle=round(est_ang, 1))
            for k in args.ks:
                f = wiener(g, psf, k=k)
                rec[f"known_k{k}"] = {"cer": cer_of(f, gt, args.out / f"{tag}_known_k{k}.png"),
                                      "psnr": peak_signal_noise_ratio(orig, f), "ssim": structural_similarity(orig, f)}
            k_mid = args.ks[len(args.ks) // 2]
            fb = wiener(g, motion_psf(est_len, est_ang), k=k_mid)
            rec["blind"] = {"k": k_mid, "cer": cer_of(fb, gt, args.out / f"{tag}_blind.png"),
                            "psnr": peak_signal_noise_ratio(orig, fb), "ssim": structural_similarity(orig, fb)}
            recs.append(rec)
            print(json.dumps({k: v for k, v in rec.items()}, default=float))
    header = {"tesseract": tesseract_version(), "ocr_config": OCR_CONFIG, "dpi": args.dpi, "seed": SEED}
    (args.out / "results.json").write_text(json.dumps({"header": header, "records": recs}, indent=1, default=float))


if __name__ == "__main__":
    main()
