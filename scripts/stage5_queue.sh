#!/bin/bash
# Stage 5 queue (after the page_mask fix): every run whose deshadow step can see a full-frame page.
cd "$(dirname "$0")/.."
bash scripts/stage5_compare_shadow.sh > results/stage5/compare/shadow.log 2>&1
bash scripts/stage5_order.sh wiener_adaptive persp_robust msr final > results/stage5/order_final.log 2>&1
SETS="shadow blur combo" bash scripts/stage5_synth.sh wiener_adaptive persp_robust msr > results/stage5/synth.log 2>&1
bash scripts/stage5_order.sh wiener persp shadow primary > results/stage5/order_primary.log 2>&1
bash scripts/stage5_order.sh wiener_adaptive persp_robust 'msr{"binarize": false}' gray > results/stage5/order_gray.log 2>&1
echo QUEUE_DONE
