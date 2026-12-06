"""Perspective rectification, improved version for the own-capture photos: candidate fusion + checks.

Hough + RANSAC fails when a hard shadow edge forms a long straight line (it keeps only the lit part
or finds no page) and when a cloth fold above the page forms one (it overshoots); the contour method
needs the whole outline against a darker background. Both kinds of
mistake are visible locally along the wrong side. At every point of a real border there is either an
edge, or paper just inside and darker background just outside (a hand or shadow can hide the edge but
not the step). Along an overshooting side there is cloth on both sides and no edge.
All candidates of both methods are checked; among those whose four sides are border at >= 80% of
their points, the largest wins (a shadow edge inside the page passes too, but the whole page is larger).
Fallback when nothing passes: the best-scoring Hough quad, then the contour quad, then a pure
rotation (deskew) from the dominant text-line direction."""
from dataclasses import dataclass

import cv2
import numpy as np

from .contour_homography import WORK_SIDE, Rectified, _on_frame, _quads, find_page, order_corners, warp
from .hough_ransac import _edges, hough_candidates


PAPER_FRAC = 0.35  # just inside a border is paper: at least this fraction of the page's bright level
RULE = "either"  # which per-point evidence counts as border (see side_support)


@dataclass
class Checked:
    corners: np.ndarray
    source: str
    support: float  # the weakest side's border-support fraction


def side_support(small: np.ndarray, edges_dil: np.ndarray, quad: np.ndarray, off: float = 6.0,
                 min_step: float = 8.0, samples: int = 120) -> list[float]:
    """Per side, the fraction of points along it that look like a page border: an edge pixel there, or
    the strip just inside at least `min_step` gray levels brighter than the strip just outside. Points
    whose outside strip leaves the frame count as border (the page may touch the frame)."""
    h, w = small.shape
    c = quad.mean(0)
    mask = np.zeros(small.shape, np.uint8)
    cv2.fillConvexPoly(mask, np.rint(quad).astype(np.int32), 1)
    paper = float(np.percentile(small[mask > 0], 90)) if mask.any() else 255.0
    out = []
    for a, b in zip(quad, np.roll(quad, -1, axis=0)):
        t = np.linspace(0.03, 0.97, samples)[:, None]
        p = a + t * (b - a)
        d = b - a
        n = np.array([-d[1], d[0]]) / max(np.linalg.norm(d), 1e-9)
        if n @ (c - (a + b) / 2) < 0:
            n = -n  # inward normal
        def look(img, q, default):
            q = np.rint(q).astype(int)
            ok = (q[:, 0] >= 0) & (q[:, 0] < w) & (q[:, 1] >= 0) & (q[:, 1] < h)
            v = np.full(len(q), default, np.float32)
            v[ok] = img[q[ok, 1], q[ok, 0]]
            return v
        edge = look(edges_dil, p, 255) > 0
        inside = look(small, p + off * n, 0)
        outside = look(small, p - off * n, -1e3)
        step = inside - outside >= min_step
        evidence = {"either": edge | step, "step": step, "both": edge & step}[RULE]
        good = evidence & (inside >= PAPER_FRAC * paper)
        # an overshooting side is wrong only near one end: score each side by its worst sixth too
        chunks = np.array_split(good, 6)
        out.append(min(float(good.mean()), 2 * min(float(ch.mean()) for ch in chunks)))
    return out


def candidates(gray: np.ndarray, min_area: float = 0.2, max_area: float = 0.95) -> tuple[list[Checked], float]:
    scale = WORK_SIDE / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    blur = cv2.GaussianBlur(small, (5, 5), 0)
    min_px, max_px = min_area * small.size, max_area * small.size
    _, otsu = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    otsu = cv2.morphologyEx(otsu, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    canny = cv2.dilate(cv2.Canny(blur, 30, 90), np.ones((5, 5), np.uint8))
    quads = [("contour", order_corners(q)) for m in (otsu, canny) for q in _quads(m, min_px, max_px)
             if _on_frame(q, small.shape) < 2]
    quads += [("hough", q * scale) for q, _, _ in hough_candidates(gray, min_area, max_area)[:12]]
    edges, _ = _edges(gray)
    dil = cv2.dilate(edges, np.ones((5, 5), np.uint8))
    closed = cv2.morphologyEx(small, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15)))
    out = []
    for src, q in quads:
        out.append(Checked(q / scale, src, min(side_support(closed, dil, q))))
    return out, scale


def find_page_robust(gray: np.ndarray, min_support: float = 0.8) -> tuple[np.ndarray | None, str]:
    """(corners, how they were found: 'fused-contour' / 'fused-hough' / 'fallback-…' / 'none')."""
    cands, scale = candidates(gray)
    ok = [c for c in cands if c.support >= min_support]
    if ok:
        best = max(ok, key=lambda c: cv2.contourArea(c.corners.astype(np.float32)))
        return best.corners, "fused-" + best.source
    hough = [c for c in cands if c.source == "hough"]
    if hough:
        return hough[0].corners, "fallback-hough"
    c = find_page(gray)
    if c is not None:
        return c, "fallback-contour"
    return None, "none"


def deskew_angle(gray: np.ndarray) -> float:
    """Dominant text-line angle (degrees) from the horizontal projection profile: the rotation whose
    row sums of the binarized text have the largest variance (lines line up with rows)."""
    scale = WORK_SIDE / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ink = cv2.adaptiveThreshold(small, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 15)
    h, w = ink.shape
    best, best_v = 0.0, -1.0
    for a in np.arange(-15, 15.01, 0.5):
        m = cv2.getRotationMatrix2D((w / 2, h / 2), a, 1.0)
        v = cv2.warpAffine(ink, m, (w, h)).sum(1).astype(np.float64).var()
        if v > best_v:
            best, best_v = a, v
    return float(best)


def rectify_robust(gray: np.ndarray) -> tuple[Rectified, str]:
    corners, how = find_page_robust(gray)
    if corners is not None:
        return Rectified(warp(gray, corners), corners), how
    a = deskew_angle(gray)
    h, w = gray.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), a, 1.0)
    return Rectified(cv2.warpAffine(gray, m, (w, h), flags=cv2.INTER_CUBIC, borderValue=255), None), "deskew"
