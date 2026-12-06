#!/bin/bash
# Stage 5: perspective methods (primary / comparison / improved) on all persp photos, plus the
# Hough vote-threshold sweep on the tuning split.
set -e; source scripts/common.sh
$PY -m eval.pipeline --pipelines '{"contour": ["persp"], "hough": ["persp_hough"], "robust": ["persp_robust"]}' \
    --conditions persp "${DATA[@]}" --out results/stage5/compare/persp --workers 4
$PY -m eval.pipeline --pipelines '{"hough_v40": ["persp_hough{\"vote_threshold\": 40}"], "hough_v80": ["persp_hough{\"vote_threshold\": 80}"], "hough_v150": ["persp_hough{\"vote_threshold\": 150}"], "hough_v300": ["persp_hough{\"vote_threshold\": 300}"]}' \
    --conditions persp --split tuning "${DATA[@]}" --out results/stage5/sweeps/persp_hough --workers 4
