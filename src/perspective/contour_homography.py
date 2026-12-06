"""Perspective rectification, primary method: largest 4-corner contour + homography.

The page is the largest convex quadrilateral on the dark background. Its corners are mapped to an
upright rectangle whose size comes from the quadrilateral's own edge lengths."""
from dataclasses import dataclass

import cv2
import numpy as np

WORK_SIDE = 1000  # corner search runs on a copy downscaled to this longer side


@dataclass
class Rectified:
    image: np.ndarray
    corners: np.ndarray | None  # 4x2 (tl, tr, br, bl) in input pixels; None when no page was found

    @property
    def found(self) -> bool:
        return self.corners is not None


def order_corners(pts: np.ndarray) -> np.ndarray:
    pts = pts.reshape(4, 2).astype(np.float32)
    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
    return np.array([pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]], np.float32)


def _quads(mask: np.ndarray, min_px: float, max_px: float) -> list[np.ndarray]:
    """Convex 4-corner approximations of the large outer contours of a binary mask."""
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
        hull = cv2.convexHull(c)
        area = cv2.contourArea(hull)
        if not min_px <= area <= max_px:
            continue
        peri = cv2.arcLength(hull, True)
        for eps in (0.02, 0.03, 0.05):
            approx = cv2.approxPolyDP(hull, eps * peri, True)
            if len(approx) == 4:
                out.append(approx.reshape(4, 2).astype(np.float32))
                break
    return out


def _on_frame(quad: np.ndarray, shape: tuple[int, int], margin: float = 0.01) -> int:
    """How many corners lie on the image border (a page photographed whole has none there)."""
    h, w = shape
    mx, my = margin * w, margin * h
    return int(sum(x < mx or x > w - 1 - mx or y < my or y > h - 1 - my for x, y in quad))


def find_page(gray: np.ndarray, min_area: float = 0.2, max_area: float = 0.95) -> np.ndarray | None:
    """Corners (tl, tr, br, bl) of the page, or None when no plausible quadrilateral is found.

    Candidates come from two masks: Otsu (bright paper on a darker background) and closed Canny edges
    (the paper outline, which survives a hard shadow that splits the Otsu mask). Quadrilaterals with
    two or more corners on the image border are background regions (desk, frame), not the page. The
    largest remaining candidate wins."""
    scale = WORK_SIDE / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    blur = cv2.GaussianBlur(small, (5, 5), 0)
    min_px, max_px = min_area * small.size, max_area * small.size
    _, otsu = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    otsu = cv2.morphologyEx(otsu, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    edges = cv2.dilate(cv2.Canny(blur, 30, 90), np.ones((5, 5), np.uint8))
    candidates = [q for m in (otsu, edges) for q in _quads(m, min_px, max_px)
                  if _on_frame(q, small.shape) < 2]
    if not candidates:
        return None
    best = max(candidates, key=lambda q: cv2.contourArea(q))
    return order_corners(best / scale)


def rectify(gray: np.ndarray) -> Rectified:
    """Warped page; the input unchanged (found=False) when no page outline is detected."""
    corners = find_page(gray)
    if corners is None:
        return Rectified(gray, None)
    return Rectified(warp(gray, corners), corners)


def warp(gray: np.ndarray, corners: np.ndarray, interpolation: int = cv2.INTER_CUBIC) -> np.ndarray:
    """Map the quadrilateral (tl, tr, br, bl) to an upright rectangle sized by its own edge lengths."""
    tl, tr, br, bl = corners
    w = int(round(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))))
    h = int(round(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))))
    dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], np.float32)
    H = cv2.getPerspectiveTransform(corners.astype(np.float32), dst)
    return cv2.warpPerspective(gray, H, (w, h), flags=interpolation)
