#!/bin/bash
# Stage 2: run the three prototypes on the own-capture photos (results/stage2/<method>/).
set -e
D=data/ECE_253_Project_pictures_files
COMMON=(--csv "$D/meta.csv" --images "$D/images" --pdfs "$D/pdfs" --gt "$D/gt"
        --p0 results/stage1-baseline/p0_results.json --out results/stage2)
export PYTHONPATH=src
.venv/bin/python -m eval.prototypes --method persp "${COMMON[@]}"
.venv/bin/python -m eval.prototypes --method shadow "${COMMON[@]}"
.venv/bin/python -m eval.prototypes --method wiener "${COMMON[@]}"
