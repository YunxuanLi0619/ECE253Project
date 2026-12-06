#!/bin/bash
# After the main queue: order ablation with a gray (non-binarized) deshadow step, to test whether the
# collapse of deshadow-before-deblur orders comes from binarization.
cd "$(dirname "$0")/.."
until grep -q QUEUE_DONE results/stage5/queue.log 2>/dev/null; do sleep 30; done
bash scripts/stage5_order.sh wiener_adaptive persp_robust 'msr{"binarize": false}' gray > results/stage5/order_gray.log 2>&1
echo QUEUE2_DONE
