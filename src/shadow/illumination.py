"""Shadow removal, comparison methods: homomorphic filtering and Retinex (single- and multi-scale).

All three estimate the low-frequency illumination L of I = L x R in the log domain and remove it:
  homomorphic:  log I -> Gaussian high-emphasis filter H = (gH - gL)(1 - exp(-D^2 / 2 D0^2)) + gL -> exp
  SSR:          log I - log(G_sigma * I)
  MSR:          mean of SSR over several sigmas
The output is stretched to 0..255 (paper white) and can be binarized with the same Sauvola step as the
primary method, so the illumination estimate is the only thing that differs."""
import cv2
import numpy as np
from skimage.filters import threshold_sauvola

from common.image import to_uint8


def smooth(img: np.ndarray, sigma: float) -> np.ndarray:
    """Gaussian blur; for large sigma on a downsampled copy (illumination is smooth, and a full-size
    kernel of 6 sigma ~ 2400 px on a 24 MP photo takes minutes). Downsampling keeps sigma >= 4 px."""
    f = max(1.0, sigma / 4.0)
    if f < 2:
        return cv2.GaussianBlur(img, (0, 0), sigma)
    h, w = img.shape
    small = cv2.resize(img, (max(1, int(w / f)), max(1, int(h / f))), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), sigma / f)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def _stretch(x: np.ndarray, lo_pct: float = 0.5, hi_pct: float = 90.0) -> np.ndarray:
    """Map percentiles to 0..255; paper (the majority of pixels) ends up white."""
    lo, hi = np.percentile(x, [lo_pct, hi_pct])
    return to_uint8(255.0 * (x - lo) / max(hi - lo, 1e-6))


def homomorphic(gray: np.ndarray, sigma: float | None = None, gamma_l: float = 0.3,
                gamma_h: float = 1.2) -> np.ndarray:
    """Homomorphic filter; sigma (cutoff, in pixels of the spatial Gaussian) defaults to short/40."""
    sigma = sigma or min(gray.shape) / 40
    lg = np.log1p(gray.astype(np.float32))
    low = smooth(lg, sigma)  # spatial Gaussian == frequency-domain Gaussian low-pass
    out = gamma_l * low + gamma_h * (lg - low)
    return _stretch(out)


def ssr(gray: np.ndarray, sigma: float | None = None) -> np.ndarray:
    sigma = sigma or min(gray.shape) / 40
    lg = np.log1p(gray.astype(np.float32))
    return _stretch(lg - np.log1p(smooth(gray.astype(np.float32), sigma)))


def msr(gray: np.ndarray, sigmas: tuple[float, ...] | None = None) -> np.ndarray:
    s = min(gray.shape)
    sigmas = sigmas or (s / 160, s / 40, s / 10)
    lg = np.log1p(gray.astype(np.float32))
    g = gray.astype(np.float32)
    out = sum(lg - np.log1p(smooth(g, sg)) for sg in sigmas) / len(sigmas)
    return _stretch(out)


def finish(gray_in: np.ndarray, flat: np.ndarray, binarize: bool = True, window: int | None = None,
           k: float = 0.2, mask_outside: bool = True) -> np.ndarray:
    """Shared tail of every deshadowing method: optional Sauvola, then white outside the page."""
    if binarize:
        window = window or (max(15, min(flat.shape) // 80) | 1)
        thr = threshold_sauvola(flat, window_size=window, k=k)
        flat = np.where(flat > thr, 255, 0).astype(np.uint8)
    if mask_outside:
        from .background_division import page_mask
        mask = page_mask(gray_in)
        if mask is not None:
            flat = flat.copy()
            flat[mask == 0] = 255
    return flat
