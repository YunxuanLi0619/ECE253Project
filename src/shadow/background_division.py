"""Shadow removal, primary method: background division + Sauvola binarization.

Model I = L x R (illumination times reflectance). A large grayscale closing removes the dark text
strokes and leaves an estimate of L; I / L is a flat-lit page, which Sauvola then binarizes."""
import cv2
import numpy as np
from skimage.filters import threshold_sauvola

from common.image import to_uint8


def estimate_background(gray: np.ndarray, kernel: int) -> np.ndarray:
    """Illumination estimate: closing with a square kernel wider than a stroke, then median smoothing."""
    k = kernel | 1
    closed = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))
    return cv2.medianBlur(closed, min(k, 255) | 1)


def page_mask(gray: np.ndarray, max_ratio: float = 0.9) -> np.ndarray | None:
    """255 inside the detected page outline, 0 outside; None when no outline is found or when the
    region outside it is not darker background.

    The check matters when the page already fills the frame (a rectified page, a scan): the detector
    then latches onto a text block, and whitening "outside the page" would delete text. A real page
    lies on a background darker than the paper (median outside <= max_ratio x median inside)."""
    from perspective.contour_homography import find_page
    corners = find_page(gray)
    if corners is None:
        return None
    mask = np.zeros(gray.shape, np.uint8)
    cv2.fillConvexPoly(mask, corners.astype(np.int32), 255)
    inside, outside = gray[mask > 0], gray[mask == 0]
    if outside.size < 0.02 * gray.size or np.median(outside) > max_ratio * np.median(inside):
        return None
    return mask


def remove_shadow(gray: np.ndarray, kernel: int | None = None, window: int | None = None,
                  k: float = 0.2, binarize: bool = True, mask_outside: bool = True) -> np.ndarray:
    """Flat-lit (and by default binarized) page. kernel / window default to a fraction of the image size.

    With mask_outside, everything outside the detected page outline is set to white: dividing the
    dark background (cloth, desk) by its own estimate turns its texture into speckle that Sauvola
    keeps and Tesseract reads as garbage text."""
    short = min(gray.shape)
    kernel = kernel or max(15, short // 60)
    window = window or (max(15, short // 80) | 1)
    bg = estimate_background(gray, kernel).astype(np.float32)
    flat = to_uint8(255.0 * gray.astype(np.float32) / np.maximum(bg, 1.0))
    if binarize:
        thr = threshold_sauvola(flat, window_size=window, k=k)
        flat = np.where(flat > thr, 255, 0).astype(np.uint8)
    if mask_outside:
        mask = page_mask(gray)
        if mask is not None:
            flat[mask == 0] = 255
    return flat


def text_height(gray: np.ndarray) -> float | None:
    """Typical character height in pixels: 75th percentile of the heights of character-sized connected
    components of a locally thresholded copy (75th, so capitals and ascenders set the scale)."""
    short = min(gray.shape)
    block = max(15, short // 40) | 1
    ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, block, 15)
    n, _, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    h = stats[1:, cv2.CC_STAT_HEIGHT].astype(np.float32)
    w = stats[1:, cv2.CC_STAT_WIDTH].astype(np.float32)
    area = stats[1:, cv2.CC_STAT_AREA]
    keep = (h >= 0.003 * short) & (h <= 0.04 * short) & (w <= 3 * h) & (area >= 12)
    if keep.sum() < 50:
        return None
    return float(np.percentile(h[keep], 75))


def remove_shadow_adaptive(gray: np.ndarray, kernel_mult: float = 6.0, window_mult: float = 2.0,
                           k: float = 0.2, binarize: bool = True) -> tuple[np.ndarray, dict]:
    """Improved version: background kernel and Sauvola window scale with the measured text height
    instead of the image size. A kernel smaller than a character lets the closing keep the letter
    (it becomes 'background' and is divided away); a much larger one follows the shadow edge too
    coarsely and leaves a dark band beside it."""
    th = text_height(gray)
    if th is None:
        return remove_shadow(gray, k=k, binarize=binarize), {"text_height": None}
    kernel = int(round(kernel_mult * th)) | 1
    window = max(15, int(round(window_mult * th))) | 1
    out = remove_shadow(gray, kernel=kernel, window=window, k=k, binarize=binarize)
    return out, {"text_height": round(th, 1), "kernel": kernel, "window": window}
