"""Shadow removal under the degradation model I = L x R (illumination times reflectance).

Primary method (A): estimate L with a large morphological closing, divide it out, then
binarize with Sauvola. A-gray is the same division without the binarization (Tesseract
then thresholds the image itself). Comparison method (B): homomorphic high-emphasis
filtering of log I.

Improved version (A+): method A on the page only. The photos show desk or cloth around the
page; dividing by L amplifies its texture into noise that wrecks Tesseract's layout analysis.
A+ finds the page with the perspective corner finder and replaces everything outside it with
paper white. A+ text-scaled additionally sets the closing kernel and the Sauvola window from
the text height measured on each photo (an ablation: on our photos, all shot from a similar
distance, it ties with the fixed sizes).

Every method takes a BGR or grayscale uint8 image and returns uint8, dark text on light paper
(grayscale, except P0, which returns the photo as is).
"""
import cv2
import numpy as np

from perspective.contour import find_page_corners

# Method A / A-gray, fixed parameters in full-resolution pixels. Tuned on the tuning split
# with `python -m shadow.tune` (results/shadow_tune/tune.md).
KERNEL = 101         # closing kernel; must be wider than any text stroke
WINDOW = 31          # Sauvola window
K = 0.2              # Sauvola k
SAUVOLA_R = 128.0    # Sauvola dynamic range of the standard deviation
MEDIAN = 21          # median filter that smooths the closing's blocky output

# A+ text-scaled: kernel and window as multiples of the measured text height.
KERNEL_PER_TEXT = 4.0
WINDOW_PER_TEXT = 1.0

PAGE_SHRINK = 0.01     # pull the page quadrilateral in by 1% so its dark border line is cut off

# Method B: Gaussian high-emphasis filter H = (gH - gL)(1 - exp(-c D^2 / D0^2)) + gL,
# D in cycles per image. Applied in the spatial domain (see `_gaussian_lowpass`).
D0 = 20.0
GAMMA_L = 0.4
GAMMA_H = 1.2
C = 1.0

# Text-height probe: work at about this long side, where body text is ~10-20 px tall.
PROBE_SIDE = 2000
PROBE_KERNEL = 41
MIN_COMPONENTS = 30
FALLBACK_TEXT_HEIGHT = 25.0   # px at full resolution, used when too few glyphs are found


def to_gray(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img


def _odd(x: float, lo: int = 3) -> int:
    return max(lo, int(round(x)) | 1)


def estimate_background(gray: np.ndarray, kernel: int = KERNEL) -> np.ndarray:
    """Illumination L: a closing removes every dark structure narrower than `kernel`.

    Large kernels run on a downscaled copy (the closing costs grow with kernel area); L is
    smooth apart from shadow edges, which the upscale blurs by only a few pixels."""
    f = max(1, kernel // 32)
    h, w = gray.shape
    small = cv2.resize(gray, (w // f, h // f), interpolation=cv2.INTER_AREA) if f > 1 else gray
    se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (_odd(kernel / f),) * 2)
    bg = cv2.morphologyEx(small, cv2.MORPH_CLOSE, se)
    bg = cv2.medianBlur(bg, _odd(MEDIAN / f))
    return cv2.resize(bg, (w, h), interpolation=cv2.INTER_LINEAR) if f > 1 else bg


def divide_background(gray: np.ndarray, kernel: int = KERNEL) -> np.ndarray:
    """Reflectance R = I / L, scaled so that paper is white."""
    bg = estimate_background(gray, kernel).astype(np.float32)
    r = gray.astype(np.float32) / (bg + 1.0)
    return np.clip(r * 255, 0, 255).astype(np.uint8)


def sauvola(gray: np.ndarray, window: int = WINDOW, k: float = K) -> np.ndarray:
    """Sauvola threshold T = m (1 + k (s / R - 1)) over a `window` x `window` neighbourhood."""
    g = gray.astype(np.float32)
    size = (_odd(window), _odd(window))
    m = cv2.boxFilter(g, -1, size, borderType=cv2.BORDER_REFLECT)
    m2 = cv2.boxFilter(g * g, -1, size, borderType=cv2.BORDER_REFLECT)
    s = np.sqrt(np.maximum(m2 - m * m, 0))
    t = m * (1 + k * (s / SAUVOLA_R - 1))
    return np.where(g > t, 255, 0).astype(np.uint8)


def division_sauvola(img: np.ndarray, kernel: int = KERNEL, window: int = WINDOW, k: float = K) -> np.ndarray:
    """Method A: background division + Sauvola (binary output)."""
    return sauvola(divide_background(to_gray(img), kernel), window, k)


def division_only(img: np.ndarray, kernel: int = KERNEL) -> np.ndarray:
    """Method A-gray: background division only (grayscale output)."""
    return divide_background(to_gray(img), kernel)


def page_mask(img: np.ndarray, shrink: float = PAGE_SHRINK) -> np.ndarray | None:
    """255 inside the detected page quadrilateral, 0 outside; None if no page is found."""
    corners = find_page_corners(img)
    if corners is None:
        return None
    centre = corners.mean(axis=0)
    quad = centre + (1 - shrink) * (corners - centre)
    mask = np.zeros(img.shape[:2], np.uint8)
    cv2.fillConvexPoly(mask, np.round(quad).astype(np.int32), 255)
    return mask


def _paper_tone(img: np.ndarray, inside: np.ndarray):
    """Bright-paper level inside the page (per channel for colour), from a subsample."""
    return np.percentile(img[::8, ::8][inside[::8, ::8]], 90, axis=0).astype(img.dtype)


def on_page(method, img: np.ndarray, mask: np.ndarray | None, **kwargs) -> np.ndarray:
    """Run `method` on the page only: the area outside `mask` is filled with the input's paper
    tone before (so filters see no desk edge) and with the output's paper tone after. Filling
    with pure white instead would break Tesseract on outputs whose paper is not white (P0, B):
    its global Otsu threshold would then split white from paper and black out the page.
    No mask: run as is."""
    if mask is None:
        return method(img, **kwargs)
    inside = mask > 0
    filled = img.copy()
    filled[~inside] = _paper_tone(img, inside)
    out = method(filled, **kwargs).copy()
    out[~inside] = _paper_tone(out, inside)
    return out


def text_height(img: np.ndarray, mask: np.ndarray | None = None) -> float:
    """Median height, in full-resolution pixels, of the glyph-sized connected components
    (only those inside `mask`, if given)."""
    gray = to_gray(img)
    f = max(1, round(max(gray.shape) / PROBE_SIDE))
    h, w = gray.shape
    small = cv2.resize(gray, (w // f, h // f), interpolation=cv2.INTER_AREA) if f > 1 else gray
    norm = divide_background(small, PROBE_KERNEL)
    _, ink = cv2.threshold(norm, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    _, _, stats, centroids = cv2.connectedComponentsWithStats(ink, connectivity=8)
    cw, ch, area = (stats[1:, i] for i in (cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT, cv2.CC_STAT_AREA))
    sh, sw = small.shape
    glyph = ((ch >= 5) & (ch <= 0.03 * sh) & (cw <= 0.03 * sw) & (cw <= 3 * ch)
             & (area >= 10) & (area >= 0.1 * cw * ch))
    if mask is not None:
        cx, cy = (np.clip((centroids[1:, i] * f).astype(int), 0, n - 1) for i, n in ((0, w), (1, h)))
        glyph &= mask[cy, cx] > 0
    if glyph.sum() < MIN_COMPONENTS:
        return FALLBACK_TEXT_HEIGHT
    return float(np.median(ch[glyph]) * f)


def adaptive_params(img: np.ndarray, kernel_per_text: float = KERNEL_PER_TEXT,
                    window_per_text: float = WINDOW_PER_TEXT,
                    mask: np.ndarray | None = None) -> tuple[float, int, int]:
    """(text height, closing kernel, Sauvola window) for one photo."""
    th = text_height(img, mask)
    return th, _odd(kernel_per_text * th, lo=15), _odd(window_per_text * th, lo=15)


def division_sauvola_page(img: np.ndarray, kernel: int = KERNEL, window: int = WINDOW, k: float = K,
                          mask_page: bool = True) -> np.ndarray:
    """Improved version A+: method A on the page only.

    Use mask_page=False on an image that is already cropped to the page (e.g. after perspective
    rectification), where a table border could be mistaken for the page edge; that is plain A."""
    mask = page_mask(img) if mask_page else None
    return on_page(division_sauvola, img, mask, kernel=kernel, window=window, k=k)


def division_sauvola_adaptive(img: np.ndarray, kernel_per_text: float = KERNEL_PER_TEXT,
                              window_per_text: float = WINDOW_PER_TEXT, k: float = K,
                              mask_page: bool = True) -> np.ndarray:
    """A+ text-scaled: A+ with kernel and window scaled to the measured text height."""
    mask = page_mask(img) if mask_page else None
    _, kernel, window = adaptive_params(img, kernel_per_text, window_per_text, mask)
    return on_page(division_sauvola, img, mask, kernel=kernel, window=window, k=k)


def _gaussian_lowpass(f: np.ndarray, sigma_y: float, sigma_x: float) -> np.ndarray:
    """Gaussian blur with large sigmas, computed on a downscaled copy."""
    q = max(1, int(min(sigma_y, sigma_x) // 8))
    h, w = f.shape
    small = cv2.resize(f, (w // q, h // q), interpolation=cv2.INTER_AREA) if q > 1 else f
    low = cv2.GaussianBlur(small, (0, 0), sigmaX=sigma_x / q, sigmaY=sigma_y / q,
                           borderType=cv2.BORDER_REFLECT)
    return cv2.resize(low, (w, h), interpolation=cv2.INTER_LINEAR) if q > 1 else low


def homomorphic(img: np.ndarray, d0: float = D0, gamma_l: float = GAMMA_L,
                gamma_h: float = GAMMA_H, c: float = C) -> np.ndarray:
    """Method B: g = gH log I - (gH - gL) G * log I, the spatial form of the high-emphasis filter.

    The frequency response exp(-c D^2 / D0^2), D in cycles per image, is a Gaussian blur with
    sigma = N sqrt(c) / (sqrt(2) pi D0) pixels along an image side of N pixels."""
    f = np.log1p(to_gray(img).astype(np.float32))
    rows, cols = f.shape
    sigma_y, sigma_x = (n * np.sqrt(c) / (np.sqrt(2) * np.pi * d0) for n in (rows, cols))
    g = gamma_h * f - (gamma_h - gamma_l) * _gaussian_lowpass(f, sigma_y, sigma_x)
    out = np.expm1(g)
    lo, hi = np.percentile(out[::4, ::4], [0.5, 99.5])
    return np.clip((out - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)


def identity(img: np.ndarray) -> np.ndarray:
    return img


METHODS = {
    "P0": identity,
    "A": division_sauvola,
    "A-gray": division_only,
    "B": homomorphic,
    "A+": division_sauvola_page,
    "A+ text-scaled": division_sauvola_adaptive,
}
