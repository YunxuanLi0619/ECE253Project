#!/bin/bash
# Stage 5 queue 3 (after seeding RANSAC per line fit): every run that uses persp_hough or persp_robust.
cd "$(dirname "$0")/.."
bash scripts/stage5_p1_grid.sh > results/stage5/p1_grid.log 2>&1
bash scripts/stage5_order.sh wiener_adaptive persp_robust msr final > results/stage5/order_final.log 2>&1
bash scripts/stage5_order.sh wiener_adaptive persp_robust 'msr{"binarize": false}' gray > results/stage5/order_gray.log 2>&1
SETS="persp combo" bash scripts/stage5_synth.sh wiener_adaptive persp_robust msr > results/stage5/synth.log 2>&1
mv results/stage5/synth/combo.json results/stage5/synth/combo_improved_chain.json
cp results/stage5/synth/combo_primary_chain.json results/stage5/synth/combo.json
echo QUEUE3_DONE
