# OCR Preprocessing for Phone-Captured Documents

ECE 253 final project, by Yunxuan Li, Xiaoci Cao and David Chhuon-Chan.

Phone photos of documents often have motion blur, shadows and perspective distortion, and each one
raises the error of OCR. This repository restores such photos with classical image processing and
measures every method by the character error rate (CER) of a fixed Tesseract configuration. We test
each defect on its own, and then all three together in all six processing orders.

- Report: [`report/report.pdf`](report/report.pdf)
- Presentation: [`presentation/`](presentation/) (slides as PDF and the speaker script)

## Main results (test pages, page-macro CER, paper + book)

| Defect | No processing | Best method | CER |
|---|---|---|---|
| Perspective | 22.5% | fused contour/Hough detector with border checks + homography | 5.2% |
| Shadow | 24.7% | page-only background division + Sauvola (A+) | 0.9% (tables 40% → 2%) |
| Motion blur | 43.2% | cepstral PSF + Wiener with noise-adaptive K | 32.7% |
| All three | 60.3% | deblur → rectify → deshadow (P1) | 14.0% |

Every order that binarizes before deblurring is no better than no processing.

## Repository layout

| Path | Contents |
|---|---|
| `src/eval/` | Dataset checks, ground truth, OCR (Tesseract), CER/WER, the pipeline runner (`eval.pipeline`) |
| `src/pipeline/steps.py` | Registry of preprocessing steps (deblur, rectify, deshadow variants) |
| `src/deblur/` | Cepstral PSF estimate, Wiener, Richardson–Lucy, noise-adaptive Wiener |
| `src/perspective/` | Contour + homography, Hough + RANSAC, fused detector; teammate Method A (`contour.py`, `run.py`) |
| `src/shadow/` | Background division, homomorphic/Retinex; teammate A/A+ (`methods.py`, `run.py`) |
| `src/synth/` | Synthetic degradations with known parameters, and the experiments on them |
| `src/report/` | Tables, figures and statistics (paired page bootstrap) for the report |
| `scripts/` | One shell script per experiment (stage 5 = method comparisons, sweeps, order ablation) |
| `dataset/` | `meta.csv` (one row per photo), `pages.csv`, the source PDF, and the reviewed ground truth |
| `tests/` | Unit tests (`pytest`) |
| `docs/adr/` | Design decisions (evaluation protocol, ground truth, method selection) |

## Dataset

There are 18 printed English pages (6 paper, 5 book, 4 table, 3 receipt). Each page was photographed
12 times with an iPhone under a desk lamp:

- 1 clean
- 3 motion blur
- 3 shadow
- 3 perspective (15°, 30°, 45°)
- 2 combo (all three defects at once)

That makes 216 photos. Six pages (p01, p07, p13, p18, p23, p31) are the tuning split; every
parameter was chosen on them. The other 12 are the test split.

- `dataset/meta.csv` lists every photo with its page, document type, condition and split.
- The ground truth is the PDF's text layer (`dataset/pdfs/OCR_Dataset_36_Pages.pdf`).
- The two-column pages p07 and p09 use the reviewed reading-order files in `dataset/gt/`.
- The photos (about 940 MB) are the `images.zip` asset of the GitHub release
  [`dataset-v1`](https://github.com/YunxuanLi0619/ECE253Project/releases/tag/dataset-v1).

## Reproducing the results

Requirements: Python 3.12, Tesseract 5.5.3 (`brew install tesseract` or `apt install tesseract-ocr`)
and poppler (`pdftotext`).

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.lock.txt
export PYTHONPATH=src

# 1. Data: the scripts expect data/ECE_253_Project_pictures_files/{meta.csv,images/,pdfs/,gt/}
mkdir -p data/ECE_253_Project_pictures_files && cp -r dataset/* data/ECE_253_Project_pictures_files/
curl -L -o images.zip https://github.com/YunxuanLi0619/ECE253Project/releases/download/dataset-v1/images.zip
unzip images.zip -d data/ECE_253_Project_pictures_files/

# 2. Baseline (no preprocessing): writes results/stage1-baseline/p0_results.json
D=data/ECE_253_Project_pictures_files
.venv/bin/python -m eval.cli report --csv $D/meta.csv --images $D/images --pdfs $D/pdfs \
    --gt $D/gt --out results/stage1-baseline

# 3. Experiments (each writes results/stage5/...; set the number of workers in the scripts)
bash scripts/stage5_compare_persp.sh      # perspective methods + Hough sweep
bash scripts/stage5_compare_shadow.sh     # shadow methods
bash scripts/stage5_sweep_shadow.sh
bash scripts/stage5_compare_blur.sh       # blur methods
bash scripts/stage5_sweep_blur.sh
bash scripts/stage5_p1_grid.sh            # choose the chain on the tuning combo photos
bash scripts/stage5_order.sh wiener persp shadow primary   # order ablation P0-P6
bash scripts/stage5_order_aplus.sh        # order ablation with A+ as the deshadow step
bash scripts/stage5_queue3.sh             # improved chain, gray control, synthetic sets
bash scripts/stage5_synth.sh wiener persp shadow           # synthetic experiments (primary chain)

# Teammates' standalone scripts (same protocol)
.venv/bin/python -m shadow.run --help
.venv/bin/python -m perspective.run --help

# 4. Tables and figures for the report
.venv/bin/python -m report.tables
.venv/bin/python -m report.figures --order-run primary
cd report && tectonic -X compile report.tex
```

To run one pipeline on chosen photos:

```bash
.venv/bin/python -m eval.pipeline --pipelines '{"P1": ["wiener", "persp", "shadow_aplus"]}' \
    --conditions combo --split test --csv $D/meta.csv --images $D/images --pdfs $D/pdfs --gt $D/gt \
    --p0 results/stage1-baseline/p0_results.json --out results/my_run
```

Run the unit tests with `PYTHONPATH=src .venv/bin/python -m pytest -q`.

## Evaluation protocol

- **OCR:** Tesseract 5.5.3, English, PSM 3, OEM 1, fixed for the whole project.
- **Metrics:** reference and OCR text are NFKC- and whitespace-normalized, then CER and WER are
  computed with `jiwer`.
- **Averaging:** shots of a page are averaged first, then pages (macro mean).
- **Intervals:** 95% intervals come from a paired bootstrap over pages (10,000 draws, seed 253).
- **Randomness:** RANSAC is seeded per line fit, so results do not depend on how work is split
  across processes.
