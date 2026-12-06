#!/bin/bash
# Stage 5: deshadowing methods (primary / comparisons / improved) on all shadow photos (frozen parameters).
set -e; source scripts/common.sh
$PY -m eval.pipeline --pipelines '{"bgdiv": ["shadow"], "bgdiv_gray": ["shadow{\"binarize\": false}"], "homomorphic": ["homomorphic"], "ssr": ["ssr"], "msr": ["msr"], "adaptive": ["shadow_adaptive"]}' \
    --conditions shadow "${DATA[@]}" --out results/stage5/compare/shadow --workers 6
