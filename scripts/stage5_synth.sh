#!/bin/bash
# Stage 5: synthetic experiments on the 18 photographed pages (digital originals, known parameters).
# Usage: scripts/stage5_synth.sh [DEBLUR_STEP] [RECTIFY_STEP] [DESHADOW_STEP]
set -e; source scripts/common.sh
$PY -m synth.experiments --pdf "$D/pdfs/OCR_Dataset_36_Pages.pdf" --gt-dir "$D/gt" \
    --pages 1 2 3 7 8 9 13 14 15 18 19 23 24 25 26 31 32 33 \
    --deblur "${1:-wiener}" --rectify "${2:-persp_robust}" --deshadow "${3:-shadow}" \
    --out results/stage5/synth --workers 6 ${SETS:+--sets $SETS}
