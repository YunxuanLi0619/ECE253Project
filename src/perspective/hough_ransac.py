"""Perspective rectification, comparison method: Hough lines + RANSAC line fits + homography.

Instead of tracing one closed contour, the four page borders are found as separate straight lines:
  1. Canny edges (on a copy with longer side WORK_SIDE); probabilistic Hough keeps long segments
     (text lines are broken into short pieces and drop out).
  2. Segments are split into near-horizontal and near-vertical groups and merged into line clusters.
  3. Each cluster is refitted with RANSAC on the edge pixels near it (robust to a hand or shadow that
     covers part of the border).
  4. Every (top, bottom, left, right) combination of the strongest clusters forms a quadrilateral; the
     one whose sides are best covered by edge pixels wins.
A border may be partly hidden: the intersection of the extended lines still gives the corner."""
from itertools import combinations

import cv2
import numpy as np

from .contour_homography import WORK_SIDE, Rectified, _on_frame, order_corners, warp

SEED = 253  # each line fit starts from this seed, so a result does not depend on what ran before it


def _edges(gray: np.ndarray) -> tuple[np.ndarray, float]:
    scale = WORK_SIDE / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    # closing wipes out the dark text strokes (and their many short parallel edges) on the bright page,
    # leaving the paper/background border as the dominant straight edge
    closed = cv2.morphologyEx(small, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15)))
    blur = cv2.GaussianBlur(closed, (5, 5), 0)
    return cv2.Canny(blur, 30, 90), scale


def _line_through(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Homogeneous line (a, b, c), a^2 + b^2 = 1."""
    l = np.cross([*p, 1.0], [*q, 1.0])
    return l / max(np.hypot(l[0], l[1]), 1e-9)


def ransac_line(pts: np.ndarray, iters: int = 200, tol: float = 2.0) -> tuple[np.ndarray, int]:
    """Best line through 2-point samples (most inliers within tol px), refined by least squares."""
    rng = np.random.default_rng(SEED)
    best, best_n = None, -1
    n = len(pts)
    for _ in range(iters):
        i, j = rng.choice(n, 2, replace=False)
        if np.allclose(pts[i], pts[j]):
            continue
        l = _line_through(pts[i], pts[j])
        inl = np.abs(pts @ l[:2] + l[2]) < tol
        if inl.sum() > best_n:
            best, best_n = inl, int(inl.sum())
    p = pts[best]
    mean = p.mean(0)
    _, _, vt = np.linalg.svd(p - mean)
    normal = vt[1]
    return np.array([normal[0], normal[1], -normal @ mean]), best_n


def _clusters(segs: np.ndarray, horizontal: bool) -> list[np.ndarray]:
    """Merge segments of one orientation into lines; returns one representative segment per cluster,
    longest-support first."""
    out: list[tuple[float, list]] = []
    for x1, y1, x2, y2 in segs:
        l = _line_through(np.array([x1, y1], float), np.array([x2, y2], float))
        mid = np.array([(x1 + x2) / 2, (y1 + y2) / 2])
        length = np.hypot(x2 - x1, y2 - y1)
        for c in out:
            l2 = c[1][0][0]
            if abs(abs(l[:2] @ l2[:2]) - 1) < 1 - np.cos(np.radians(4)) and abs(mid @ l2[:2] + l2[2]) < 12:
                c[1].append((l, length))
                c[0] += length
                break
        else:
            out.append([length, [(l, length)]])
    out.sort(key=lambda c: -c[0])
    return [c[1][0][0] for c in out]


def _intersect(l1: np.ndarray, l2: np.ndarray) -> np.ndarray | None:
    p = np.cross(l1, l2)
    if abs(p[2]) < 1e-9:
        return None
    return p[:2] / p[2]


def side_coverage(edges_dil: np.ndarray, quad: np.ndarray, samples: int = 200) -> float:
    """Fraction of points along the four sides that lie on (dilated) edge pixels."""
    h, w = edges_dil.shape
    hit = tot = 0
    for a, b in zip(quad, np.roll(quad, -1, axis=0)):
        t = np.linspace(0.02, 0.98, samples)[:, None]
        pts = np.rint(a + t * (b - a)).astype(int)
        ok = (pts[:, 0] >= 0) & (pts[:, 0] < w) & (pts[:, 1] >= 0) & (pts[:, 1] < h)
        hit += int(edges_dil[pts[ok, 1], pts[ok, 0]].astype(bool).sum())
        tot += samples
    return hit / tot


def find_page_hough(gray: np.ndarray, min_area: float = 0.2, max_area: float = 0.95,
                    vote_threshold: int = 80, top_k: int = 6) -> tuple[np.ndarray | None, float]:
    """(corners tl,tr,br,bl in input pixels or None, side coverage of the winner)."""
    cands = hough_candidates(gray, min_area, max_area, vote_threshold, top_k)
    if not cands:
        return None, 0.0
    quad, cov, _ = cands[0]
    return quad, cov


def hough_candidates(gray: np.ndarray, min_area: float = 0.2, max_area: float = 0.95,
                     vote_threshold: int = 80, top_k: int = 6) -> list[tuple[np.ndarray, float, float]]:
    """All valid quadrilaterals as (corners in input pixels, side coverage, score), best score first."""
    edges, scale = _edges(gray)
    h, w = edges.shape
    segs = cv2.HoughLinesP(edges, 1, np.pi / 180, vote_threshold, minLineLength=0.12 * max(h, w),
                           maxLineGap=0.02 * max(h, w))
    if segs is None:
        return []
    segs = np.asarray(segs).reshape(-1, 4).astype(float)
    ang = np.degrees(np.arctan2(segs[:, 3] - segs[:, 1], segs[:, 2] - segs[:, 0])) % 180
    horiz = (ang < 45) | (ang > 135)
    ys, xs = np.nonzero(edges)
    pts = np.column_stack([xs, ys]).astype(float)
    lines = {}
    for name, sel in (("h", horiz), ("v", ~horiz)):
        fitted = []
        for l in _clusters(segs[sel], name == "h")[:top_k]:
            near = pts[np.abs(pts @ l[:2] + l[2]) < 6]
            fitted.append(ransac_line(near)[0] if len(near) >= 20 else l)
        lines[name] = fitted
    dil = cv2.dilate(edges, np.ones((5, 5), np.uint8))
    out = []
    for h1, h2 in combinations(lines["h"], 2):
        for v1, v2 in combinations(lines["v"], 2):
            c = [_intersect(a, b) for a in (h1, h2) for b in (v1, v2)]
            if any(p is None for p in c):
                continue
            quad = order_corners(np.array(c))
            area = cv2.contourArea(quad)
            if not (min_area * h * w <= area <= max_area * h * w) or not cv2.isContourConvex(quad.astype(np.float32)):
                continue
            if _on_frame(quad, (h, w)) >= 2:
                continue
            cov = side_coverage(dil, quad)
            score = cov ** 4 * np.sqrt(area)  # edge support first; among well-supported quads the larger
            out.append((quad / scale, cov, score))
    out.sort(key=lambda c: -c[2])
    return out


def rectify_hough(gray: np.ndarray, **kw) -> Rectified:
    corners, _ = find_page_hough(gray, **kw)
    return Rectified(gray, None) if corners is None else Rectified(warp(gray, corners), corners)
