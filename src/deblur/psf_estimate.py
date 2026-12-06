"""Blind linear-motion PSF estimate from the cepstrum.

A linear motion blur of length L at angle theta multiplies the spectrum by a sinc whose zeros repeat
every 1/L; in the (real) cepstrum this shows up as a negative peak at distance L along theta."""
import numpy as np


def estimate_motion(gray: np.ndarray, min_len: int = 3, max_len: int = 40, crop: int = 1024) -> tuple[float, float]:
    """(length in pixels, angle in degrees, 0 = horizontal, counter-clockwise) of the dominant motion.

    Runs at full resolution on the central crop x crop window (phone blur is a few to a few tens of
    pixels; downscaling would erase it). max_len stays below the text line pitch, whose periodicity
    also leaves cepstral peaks."""
    h, w = gray.shape
    y0, x0 = max(0, (h - crop) // 2), max(0, (w - crop) // 2)
    g = gray[y0:y0 + crop, x0:x0 + crop]
    scale = 1.0
    f = g.astype(np.float32) - g.mean()
    win = np.outer(np.hanning(f.shape[0]), np.hanning(f.shape[1])).astype(np.float32)
    cep = np.real(np.fft.ifft2(np.log1p(np.abs(np.fft.fft2(f * win)))))
    cep = np.fft.fftshift(cep)
    cy, cx = np.array(cep.shape) // 2
    yy, xx = np.mgrid[:cep.shape[0], :cep.shape[1]]
    r = np.hypot(yy - cy, xx - cx)
    lo, hi = max(2, min_len * scale), max(3, max_len * scale)
    band = (r >= lo) & (r <= hi) & (yy <= cy)  # cepstrum is symmetric: half plane is enough
    vals = np.where(band, cep, np.inf)
    y, x = np.unravel_index(np.argmin(vals), vals.shape)
    length = np.hypot(y - cy, x - cx) / scale
    angle = np.degrees(np.arctan2(cy - y, x - cx)) % 180.0
    return float(length), float(angle)
