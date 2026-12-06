#!/bin/bash
# Stage 5: Wiener K / RL iterations / adaptive-K sweep on the tuning-split blur photos.
set -e; source scripts/common.sh
$PY -m eval.pipeline --pipelines @results/stage5/sweeps/blur_pipelines.json --conditions blur --split tuning \
    "${DATA[@]}" --out results/stage5/sweeps/blur --workers 5
