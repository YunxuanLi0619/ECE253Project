#!/bin/bash
# Stage 5: deblurring methods (primary / comparison / improved) on all blur photos (frozen parameters).
set -e; source scripts/common.sh
$PY -m eval.pipeline --pipelines '{"wiener": ["wiener{\"k\": 0.02}"], "rl": ["rl{\"iterations\": 40}"], "adaptive": ["wiener_adaptive"]}' \
    --conditions blur "${DATA[@]}" --out results/stage5/compare/blur --workers 4
