"""Method A (learning-free): contour corners -> homography -> bilinear rectification.

Pipeline: grayscale -> Gaussian blur -> Canny -> dilate -> largest external contours ->
Douglas-Peucker polygon approximation -> first convex quadrilateral covering enough of the
frame -> order corners -> DLT homography (cv2.getPerspectiveTransform) -> warp with bilinear
interpolation. The output keeps the page's measured aspect ratio, with its long side scaled to
the size of a letter page at 300 DPI.
"""
from dataclasses import dataclass

import cv2
import numpy as np

DETECT_MAX_SIDE = 1000      # corners are found on a downscaled copy, then mapped back
MIN_PAGE_AREA_FRAC = 0.20   # a page candidate must cover at least this much of the frame
APPROX_EPS_FRAC = 0.02      # Douglas-Peucker tolerance as a fraction of the contour perimeter
TARGET_LONG_SIDE = 3300     # 11 in x 300 DPI


@dataclass
class Rectified:
    image: np.ndarray          # rectified page, or the untouched input when no corners were found
    corners: np.ndarray | None # 4x2 float32 corners in input-image pixels (tl, tr, br, bl)
    found: bool


def order_corners(pts: np.ndarray) -> np.ndarray:
    """Order 4 points as top-left, top-right, bottom-right, bottom-left."""
    pts = pts.reshape(4, 2).astype(np.float32)
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()  # y - x
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]],
                    dtype=np.float32)


def find_page_corners(img: np.ndarray) -> np.ndarray | None:
    """Return the page's 4 corners in input pixels, or None if no plausible quadrilateral is found."""
    h, w = img.shape[:2]
    scale = min(1.0, DETECT_MAX_SIDE / max(h, w))
    small = cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY) if small.ndim == 3 else small
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(gray, 50, 150)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    frame_area = small.shape[0] * small.shape[1]
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:10]:
        if cv2.contourArea(c) < MIN_PAGE_AREA_FRAC * frame_area:
            break
        approx = cv2.approxPolyDP(c, APPROX_EPS_FRAC * cv2.arcLength(c, True), True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            return order_corners(approx) / scale
    return None


def warp_to_page(img: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """Map the quadrilateral to an upright rectangle with the page's measured aspect ratio."""
    tl, tr, br, bl = corners
    width = max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))
    height = max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))
    k = TARGET_LONG_SIDE / max(width, height)
    out_w, out_h = round(width * k), round(height * k)
    dst = np.array([[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]], dtype=np.float32)
    H = cv2.getPerspectiveTransform(corners.astype(np.float32), dst)
    return cv2.warpPerspective(img, H, (out_w, out_h), flags=cv2.INTER_LINEAR)


def rectify(img: np.ndarray) -> Rectified:
    corners = find_page_corners(img)
    if corners is None:
        return Rectified(img, None, False)
    return Rectified(warp_to_page(img, corners), corners, True)


def draw_corners(img: np.ndarray, corners: np.ndarray | None) -> np.ndarray:
    """Copy of the input with the detected quadrilateral drawn on it (for slides / debugging)."""
    out = img.copy()
    if corners is not None:
        t = max(3, round(max(img.shape[:2]) / 300))
        cv2.polylines(out, [corners.astype(np.int32)], True, (0, 255, 0), t)
        for p in corners.astype(np.int32):
            cv2.circle(out, tuple(int(v) for v in p), 4 * t, (0, 0, 255), -1)
    return out