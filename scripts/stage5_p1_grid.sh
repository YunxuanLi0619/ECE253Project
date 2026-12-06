#!/bin/bash
# Stage 5: which component choice makes P1 (deblur -> rectify -> deshadow) best on the real combo photos?
# 2 x 2 x 2 grid: B in {wiener, wiener_adaptive}, R in {persp, persp_robust}, S in {shadow, msr, shadow_adaptive}.
set -e; source scripts/common.sh
J=$($PY - <<'PYEOF'
import json, itertools
o = {"P0": []}
for b, r, s in itertools.product(["wiener", "wiener_adaptive"], ["persp", "persp_robust"], ["shadow", "msr", "shadow_adaptive"]):
    o[f"{b}|{r}|{s}"] = [b, r, s]
print(json.dumps(o))
PYEOF
)
$PY -m eval.pipeline --pipelines "$J" --conditions combo "${DATA[@]}" --out "results/stage5/order/p1_grid" --workers 6
