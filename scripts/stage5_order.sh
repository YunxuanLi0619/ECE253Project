#!/bin/bash
# Stage 5: P0-P6 order ablation on the real combo photos (all 36; reported by split).
# Usage: scripts/stage5_order.sh DEBLUR_STEP RECTIFY_STEP DESHADOW_STEP OUT_NAME
set -e; source scripts/common.sh
B="$1"; R="$2"; S="$3"
J=$($PY - "$B" "$R" "$S" <<'PYEOF'
import json, sys
b, r, s = sys.argv[1:]
o = {"P0": [], "P1": [b, r, s], "P2": [b, s, r], "P3": [r, b, s], "P4": [r, s, b], "P5": [s, b, r], "P6": [s, r, b]}
print(json.dumps(o))
PYEOF
)
$PY -m eval.pipeline --pipelines "$J" --conditions combo "${DATA[@]}" --out "results/stage5/order/$4" --workers 6
