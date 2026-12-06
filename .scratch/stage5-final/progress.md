# Stage 5-6 progress (2026-12-05, late evening) — agent work complete

All experiments, report and slides are done. Nothing committed (commit only if asked).

## Headline results (page-macro CER, paper+book)
- Single defects (test, 7 pages): persp 22.5 -> 5.2 (fused) | shadow 24.7 -> 1-2 | blur 43.2 -> 32.7 (adaptive K).
- Chain chosen on tuning combos (order/p1_grid): Wiener K=0.02 + contour + background division.
  Improved-method chain is worse (25.8 vs 14.0). See ADR-0004 addendum.
- Order ablation, chosen chain (order/primary), 11 pages: P0 60.3 | P1 14.0 (-46.3 [-53.3,-39.5], 11/11) |
  P2 43.6 | P3 20.4 (P1-P3 -6.5 [-13.5,-0.1]) | P4 58.6 | P5 62.0 | P6 55.0. WER 69.3 -> 30.4.
- Controls: order/final (improved chain, P4-6 95-98%); order/gray (gray deshadow: P4 29.8 ≈ P1 31.8).
- Synthetic combo, chosen chain: P1 33.2, oracle 1.6, only-R-estimated 40.2 (contour fails 15/22).
- Adaptive K on synthetic blur hits cap 0.1 (10.7% vs 0.7% fixed K).

## Deliverables
- Report: report/report.pdf (8 pages, tectonic -X compile report/report.tex).
- Slides (13): https://claude.ai/artifact/BnFxokD3B7rmVv1dWYi6yR (files in scratchpad deck/).
- Tables: results/stage5/tables.md (python -m report.tables). Figures: results/figures, report/fig.

## Human tasks (.scratch/stage5-final/issues/01-03)
- Confirm team/contribution (report says individual, 100%).
- Check course page limit for the report (currently 8 pages).
- Share + upload slides by 12/7 11:59pm; rehearse.
- Submit report by 12/11.

## Update: shadow method A+ (teammate, branch origin/shadow) adopted
- Reproduced on our data (results/stage5/compare/shadow_teammate, run from a worktree of origin/shadow):
  test 36 shadow photos 27.9 -> 5.8 (image mean); page-macro P+B 0.9 (-23.8 [-38.7,-6.8], 6/7), T+R 12.7, tables 2.0.
- Report (methods, Table 1, shadow discussion, abstract, conclusion) and slides (shadow, models, takeaways, limits) updated.
- Chain/order ablation still uses primary background division (A+ not run in the chain; stated in report).
- Contribution statement still says individual — must be fixed (teammates on shadow and perspective branches).

## Update 2026-12-05 night: teammate perspective + seeded RANSAC
- Teammate perspective Method A (origin/perspective) under our protocol (results/stage5/compare/persp_teammate):
  test P+B 5.6, T+R 50.6 — same as our contour (5.5 / 48.2). Fused stays primary (5.2).
- Bug: hough_ransac used one module-level RNG, so results depended on worker scheduling. Now seeded per
  line fit (SEED=253). Reran everything with persp_hough/persp_robust (scripts/stage5_queue3.sh);
  old runs kept as *_unseeded. Changes: fused T+R 40.7 -> 46.1 (vs contour not resolved, -2.1
  [-10.6,+6.0]); Hough 7.3 -> 7.7; improved chain P1 25.8 -> 26.0; gray control P4 29.8 -> 29.7.
  Chosen chain, order headline (14.0) and Hough vote threshold (80) unchanged.
- Branch origin/shadow (includes perspective) merged into local branch integrate-final.

## Update 2026-12-05 late night: final deliverables
- Order ablation with A+ as S (results/stage5/order/aplus, scripts/stage5_order_aplus.sh): P1 13.1
  (test 12.9), vs chosen chain -0.8 [-3.4,+0.7]; tuning 13.6 vs 13.1, so chain unchanged. P2 23.7.
- Report restructured to handout #7 sections (11 pages), three authors, contribution 34/33/33, GitHub link.
- Slides: 9-slide 8-minute deck (artifact v15); presentation/ has PPTX (image slides + speaker notes),
  PDF and script.md. README + dataset/ (metadata, PDF, GT); photos as release dataset-v1 images.zip.
