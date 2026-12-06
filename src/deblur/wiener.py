"""Motion deblurring, primary method: Wiener deconvolution with a linear motion PSF.

Model g = h * f + n. In the frequency domain F = conj(H) G / (|H|^2 + K), K ~ noise-to-signal ratio."""
import cv2
import numpy as np

from common.image import to_uint8


def motion_psf(length: float, angle_deg: float) -> np.ndarray:
    """Normalized linear motion kernel covering round(length) pixels at `angle_deg` (0 = horizontal).

    The length is rounded first: a cepstral estimate such as 9.4 for a 9-pixel blur must give the same
    kernel as 9, and drawing endpoints at c +- length/2 would make the line one or two pixels too long."""
    n = max(1, int(round(length)))
    size = n | 1
    psf = np.zeros((size, size), np.float32)
    c = size // 2
    if n == 1:
        psf[c, c] = 1.0
        return psf
    half = (n - 1) / 2
    shift = 4  # cv2.line takes fixed-point coordinates with 4 fractional bits
    p0 = (int(round((c - half) * 16)), c * 16)
    p1 = (int(round((c + half) * 16)), c * 16)
    cv2.line(psf, p0, p1, 1.0, 1, cv2.LINE_AA, shift)
    rot = cv2.getRotationMatrix2D((c, c), angle_deg, 1.0)
    psf = cv2.warpAffine(psf, rot, (size, size), flags=cv2.INTER_LINEAR)
    return psf / psf.sum()


def _psf_otf(psf: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    pad = np.zeros(shape, np.float32)
    kh, kw = psf.shape
    pad[:kh, :kw] = psf
    pad = np.roll(pad, (-(kh // 2), -(kw // 2)), axis=(0, 1))  # kernel centre at the origin
    return np.fft.rfft2(pad)


def blur(img: np.ndarray, psf: np.ndarray) -> np.ndarray:
    """Circular convolution with the PSF (the exact forward model Wiener inverts)."""
    f = img.astype(np.float32)
    return np.fft.irfft2(np.fft.rfft2(f) * _psf_otf(psf, f.shape), s=f.shape)


def wiener(img: np.ndarray, psf: np.ndarray, k: float = 0.01, taper: int | None = None) -> np.ndarray:
    """Wiener-deconvolved uint8 image. Edges are reflect-padded so the circular model does not ring."""
    pad = taper if taper is not None else max(psf.shape)
    f = cv2.copyMakeBorder(img.astype(np.float32), pad, pad, pad, pad, cv2.BORDER_REFLECT)
    H = _psf_otf(psf, f.shape)
    out = np.fft.irfft2(np.conj(H) * np.fft.rfft2(f) / (np.abs(H) ** 2 + k), s=f.shape)
    return to_uint8(out[pad:pad + img.shape[0], pad:pad + img.shape[1]])
