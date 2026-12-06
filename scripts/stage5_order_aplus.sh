#!/bin/bash
# Stage 6: order ablation with the adopted shadow method A+ as the deshadow step, plus P1 with plain A
# (A+ without its own page search, for a page that rectification has already cropped).
set -e; source scripts/common.sh
J='{"P0": [], "P1": ["wiener", "persp", "shadow_aplus"], "P2": ["wiener", "shadow_aplus", "persp"], "P3": ["persp", "wiener", "shadow_aplus"], "P4": ["persp", "shadow_aplus", "wiener"], "P5": ["shadow_aplus", "wiener", "persp"], "P6": ["shadow_aplus", "persp", "wiener"], "P1_A": ["wiener", "persp", "shadow_aplus{\"mask_page\": false}"]}'
$PY -m eval.pipeline --pipelines "$J" --conditions combo "${DATA[@]}" --out results/stage5/order/aplus --workers 6
