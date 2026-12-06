"""Motion deblurring, improved version for the own-capture photos.

Candidate changes to the primary method (single-crop cepstrum + Wiener with a fixed K); only 3 is on
by default, the others were rejected on the tuning split and stay available for the ablation:
  1. Tile-averaged cepstrum: the log spectra of several 512x512 tiles across the page centre are
     averaged before the inverse transform, so text layout of one crop does not dominate the peak.
  2. Confidence gate: the negative cepstral peak is scored as a z-score against the search annulus.
     A shallow peak means no measurable linear blur (or a non-linear shake); deconvolving with a
     guessed kernel then only adds ringing, so the image is returned unchanged.
  3. Noise-adaptive K: K = c * sigma_n^2 / sigma_f^2, with the noise sigma_n estimated from the
     image (Immerkaer's Laplacian-difference operator, median-based to ignore text edges) and
     sigma_f^2 the image variance, i.e. the noise-to-signal ratio the Wiener filter asks for."""
import cv2
import numpy as np

from .wiener import motion_psf, wiener

_M = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], np.float32)


def noise_sigma(gray: np.ndarray) -> float:
    """Immerkaer's estimate sigma = sqrt(pi/2) * mean|I * M| / 6, taken only over flat pixels (gradient
    below its median) so that text edges do not count as noise."""
    f = gray.astype(np.float32)
    r = np.abs(cv2.filter2D(f, -1, _M))
    grad = np.hypot(cv2.Sobel(f, cv2.CV_32F, 1, 0), cv2.Sobel(f, cv2.CV_32F, 0, 1))
    flat = grad <= np.median(grad)
    return float(np.sqrt(np.pi / 2) * r[flat].mean() / 6.0)


def tile_cepstrum(gray: np.ndarray, tile: int = 512, grid: int = 3, span: float = 0.5) -> np.ndarray:
    """fftshifted real cepstrum of the mean log-magnitude spectrum of grid x grid tiles spread over
    the central `span` fraction of the image."""
    h, w = gray.shape
    win = np.outer(np.hanning(tile), np.hanning(tile)).astype(np.float32)
    acc = np.zeros((tile, tile), np.float32)
    if grid == 1:  # the single central crop of the primary method
        ys, xs = [max(0, (h - tile) // 2)], [max(0, (w - tile) // 2)]
    else:
        ys = np.linspace(h * (1 - span) / 2, h * (1 + span) / 2 - tile, grid).astype(int)
        xs = np.linspace(w * (1 - span) / 2, w * (1 + span) / 2 - tile, grid).astype(int)
    for y in ys:
        for x in xs:
            t = gray[max(0, y):max(0, y) + tile, max(0, x):max(0, x) + tile].astype(np.float32)
            if t.shape != (tile, tile):
                continue
            acc += np.log1p(np.abs(np.fft.fft2((t - t.mean()) * win)))
    return np.fft.fftshift(np.real(np.fft.ifft2(acc)))


def estimate_motion_tiles(gray: np.ndarray, min_len: int = 3, max_len: int = 40, **kw) -> tuple[float, float, float]:
    """(length, angle, z) of the deepest negative cepstral peak in the annulus; z < 0, more negative
    = more confident."""
    cep = tile_cepstrum(gray, **kw)
    n = cep.shape[0]
    cy = cx = n // 2
    yy, xx = np.mgrid[:n, :n]
    r = np.hypot(yy - cy, xx - cx)
    band = (r >= min_len) & (r <= max_len) & (yy <= cy)
    vals = cep[band]
    y, x = np.unravel_index(np.argmin(np.where(band, cep, np.inf)), cep.shape)
    z = (cep[y, x] - vals.mean()) / max(vals.std(), 1e-9)
    return float(np.hypot(y - cy, x - cx)), float(np.degrees(np.arctan2(cy - y, x - cx)) % 180.0), float(z)


ESTIMATORS = {"crop": {"tile": 1024, "grid": 1}, "tiles": {"tile": 512, "grid": 3}}


def deblur_adaptive(gray: np.ndarray, gate_z: float = 100.0, c: float | None = 300.0, k: float | None = None,
                    k_min: float = 0.002, k_max: float = 0.1, estimator: str = "crop") -> tuple[np.ndarray, dict]:
    """K = k when given, else c * sigma_n^2 / var(image) clipped to [k_min, k_max]. The image is left
    unchanged when the cepstral z-score is above gate_z (default 100: gate off). Defaults c = 300, gate
    off were chosen on the tuning split (stage 5 sweep): the gate never helped there."""
    length, angle, z = estimate_motion_tiles(gray, **ESTIMATORS[estimator])
    sn = noise_sigma(gray)
    kk = k if k is not None else float(np.clip(c * sn ** 2 / max(gray.astype(np.float32).var(), 1.0), k_min, k_max))
    info = {"psf_length": round(length, 1), "psf_angle": round(angle, 1), "z": round(z, 1),
            "noise_sigma": round(sn, 2), "k": round(kk, 4)}
    if z > gate_z:
        return gray, {**info, "skipped": True}
    return wiener(gray, motion_psf(length, angle), k=kk), {**info, "skipped": False}
