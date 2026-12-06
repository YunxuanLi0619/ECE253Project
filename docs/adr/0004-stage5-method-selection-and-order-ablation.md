# Stage 5: how methods are selected, compared and chained

**Selection on tuning pages only.** Every parameter and every "improved version" was chosen from
sweeps on the six tuning pages (`results/stage5/sweeps/`), then frozen as the step defaults in
`src/pipeline/steps.py` before the test pages were scored (`results/stage5/compare/`). An idea that did
not help on the tuning pages is reported as rejected, not silently dropped (blur: tile-averaged
cepstrum, confidence gate). Exception, stated in the report: the border checks of the fused page
detector were developed by looking at detection overlays of all persp/combo photos (no OCR, no text),
because a mis-detected page is visible without ground truth.

**Steps are black boxes.** In the P0-P6 order ablation each step receives only the image the previous
step produced; nothing (detected corners, PSF, illumination) is passed along. This is what a deployed
pipeline in a given order would do, and it is what makes the order matter: e.g. deshadowing first
whitens the background and removes the page border the rectifier needs.

**Statistics.** Repeated shots of a page are correlated. Report tables average shots within a page,
then pages (macro), and give the 95% interval of the change against no processing by a paired page
bootstrap (`src/report/stats.py`). The headline group is the test split, paper and book; tables and
receipts are reported separately because their clean CER is dominated by Tesseract's layout analysis
(ADR-0003).

**OCR noise floor.** Writing an unprocessed photo to PNG and OCRing it again changes mean CER by about
1-2 points against the stored P0 (identity run in `results/stage5/sweeps/blur_adaptK`), so differences
of that size between methods are not claimed.

## Considered options

- Passing corners/PSF between steps: gives every order the same information and hides exactly the
  interaction the ablation is meant to measure.
- Selecting on all pages: more data for the sweeps, but then no unbiased test number exists.

## Addendum (2026-12-05): the chain is chosen as a chain

The first order ablation chained the improved single-defect winners (noise-adaptive Wiener, fused
rectifier, MSR). A 2×2×3 grid of P1 chains on the real combo photos (`results/stage5/order/p1_grid`)
showed that this chain is worse than the primary methods on the tuning combos (paper+book 23.8% vs
13.1%). MSR costs 7-10 points in the chain, the fused rectifier about 4 (three beige-desk hard-shadow
photos), and the adaptive K 7 points on tuning combos (equal on test). Decision: the order ablation
reports the chain chosen on tuning combos (Wiener K=0.02, contour, background division);
`order/final` (improved chain) and `order/gray` (MSR gray output) stay as controls. The synthetic
combo set was rerun with the chosen chain (`synth/combo.json`; the improved-chain run is kept as
`synth/combo_improved_chain.json`).
