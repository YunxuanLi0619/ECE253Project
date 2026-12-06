#!/bin/bash
# Stage 5: deshadowing comparison methods / kernel / Sauvola-k / gray-vs-binary on the tuning-split shadow photos.
set -e; source scripts/common.sh
$PY -m eval.pipeline --pipelines @results/stage5/sweeps/shadow_pipelines.json --conditions shadow --split tuning \
    "${DATA[@]}" --out results/stage5/sweeps/shadow --workers 6
