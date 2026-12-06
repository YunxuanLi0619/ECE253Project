"""Motion deblurring, comparison method: Richardson-Lucy deconvolution.

Iterative maximum-likelihood solution for Poisson noise:
    f_{t+1} = f_t * (h~ conv (g / (h conv f_t)))
with h~ the flipped PSF. The number of iterations is the regularization parameter: few iterations
under-restore, many amplify noise and ringing. Implemented with FFTs (same OTF helper as Wiener)."""
import cv2
import numpy as np
from scipy import fft as sfft

from common.image import to_uint8
from .wiener import _psf_otf


def richardson_lucy(img: np.ndarray, psf: np.ndarray, iterations: int = 15, eps: float = 1e-3) -> np.ndarray:
    """RL-deconvolved uint8 image; edges reflect-padded like `wiener`."""
    pad = max(psf.shape)
    g = cv2.copyMakeBorder(img.astype(np.float32), pad, pad, pad, pad, cv2.BORDER_REFLECT) / 255.0 + eps
    H = _psf_otf(psf, g.shape).astype(np.complex64)
    Hc = np.conj(H)
    g = g.astype(np.float32)
    f = g.copy()
    for _ in range(iterations):  # float32 scipy FFTs: half the time of numpy's float64 ones
        est = sfft.irfft2(sfft.rfft2(f) * H, s=g.shape)
        ratio = g / np.maximum(est, eps)
        f = f * sfft.irfft2(sfft.rfft2(ratio) * Hc, s=g.shape)
        f = np.clip(f, eps, 2.0)
    return to_uint8(255.0 * (f[pad:pad + img.shape[0], pad:pad + img.shape[1]] - eps))
