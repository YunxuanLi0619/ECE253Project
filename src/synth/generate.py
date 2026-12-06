"""Synthetic degradations of digital originals, applied in imaging order with known parameters.

Imaging order (plan section 4): illumination falls on the page (shadow), the camera projects the page
plane (perspective), the shaking camera integrates over the exposure (motion blur) plus sensor noise.

  shadow:      I = R * L, L = 1 - (1 - a) * S, S a half-plane mask with Gaussian-blurred edge
               (sigma 4 px = hard shadow, 60 px = soft) times a mild global gradient
  perspective: page warped onto a darker textured background by a known homography (camera tilt)
  blur:        linear motion PSF (length, angle), non-circular, + Gaussian noise
Every image comes with its parameters, so each restoration step can be swapped for an oracle."""
from dataclasses import dataclass, field

import cv2
import numpy as np

from deblur.wiener import motion_psf


@dataclass
class Degraded:
    image: np.ndarray
    params: dict = field(default_factory=dict)
    illum: np.ndarray | None = None      # page-coordinate illumination (shadow), float32
    H: np.ndarray | None = None          # page -> canvas homography
    page_shape: tuple | None = None


def shadow_map(shape, rng, hard: bool) -> tuple[np.ndarray, dict]:
    h, w = shape
    a = float(rng.uniform(0.35, 0.55))
    ang = float(rng.uniform(0, 180))
    n = np.array([np.cos(np.radians(ang)), np.sin(np.radians(ang))])
    # the line passes through a random point in the middle half of the page
    p = np.array([rng.uniform(0.25, 0.75) * w, rng.uniform(0.25, 0.75) * h])
    yy, xx = np.mgrid[:h, :w].astype(np.float32)
    S = ((xx - p[0]) * n[0] + (yy - p[1]) * n[1] > 0).astype(np.float32)
    sigma = 4.0 if hard else 60.0
    S = cv2.GaussianBlur(S, (0, 0), sigma)
    grad = 1.0 - 0.15 * (xx / w)  # mild side-light gradient
    L = (1 - (1 - a) * S) * grad
    return L.astype(np.float32), {"shadow": "hard" if hard else "soft", "a": round(a, 3), "angle": round(ang, 1)}


def tilt_homography(page_shape, rng, shrink: float, margin: float = 0.12):
    """Homography page -> canvas: top edge shortened to `shrink` of the bottom (camera tilt),
    height foreshortened accordingly, small in-plane rotation; canvas is the page size plus margins."""
    h, w = page_shape
    H_, W_ = int(h * (1 + 2 * margin)), int(w * (1 + 2 * margin))
    cx, cy = W_ / 2, H_ / 2
    hh = h * (0.55 + 0.45 * shrink) / 2  # foreshortened half height
    top, bot = w * shrink / 2, w / 2
    dst = np.float32([[cx - top, cy - hh], [cx + top, cy - hh], [cx + bot, cy + hh], [cx - bot, cy + hh]])
    rot = cv2.getRotationMatrix2D((cx, cy), float(rng.uniform(-5, 5)), 1.0)
    dst = (np.hstack([dst, np.ones((4, 1), np.float32)]) @ rot.T).astype(np.float32)
    src = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    return cv2.getPerspectiveTransform(src, dst), (H_, W_), dst


def background(shape, rng) -> np.ndarray:
    noise = cv2.GaussianBlur(rng.normal(0, 1, shape).astype(np.float32), (0, 0), 6)
    return np.clip(45 + 25 * noise / max(noise.std(), 1e-6), 0, 255).astype(np.float32)


def degrade(orig: np.ndarray, rng, shadow: str | None = None, shrink: float | None = None,
            blur: tuple[int, float] | None = None, noise: float = 2.0) -> Degraded:
    f = orig.astype(np.float32)
    d = Degraded(orig, {}, page_shape=orig.shape)
    if shadow:
        L, p = shadow_map(f.shape, rng, shadow == "hard")
        f = f * L
        d.illum, d.params = L, {**d.params, **p}
    if shrink:
        H, cshape, corners = tilt_homography(f.shape, rng, shrink)
        bg = background(cshape, rng)
        warped = cv2.warpPerspective(f, H, cshape[::-1], flags=cv2.INTER_CUBIC)
        mask = cv2.warpPerspective(np.ones_like(f), H, cshape[::-1], flags=cv2.INTER_LINEAR)
        f = warped * mask + bg * (1 - mask)
        d.H = H
        d.params = {**d.params, "shrink": shrink, "corners": corners.round(1).tolist(), "canvas_shape": list(cshape)}
    if blur:
        length, angle = blur
        f = cv2.filter2D(f, -1, motion_psf(length, angle), borderType=cv2.BORDER_REFLECT)
        d.params = {**d.params, "blur_length": length, "blur_angle": angle}
    f = f + rng.normal(0, noise, f.shape)
    d.params["noise"] = noise
    d.image = np.clip(np.rint(f), 0, 255).astype(np.uint8)
    return d


# ---------- oracle restoration steps (known parameters) ----------
def oracle_deblur(img: np.ndarray, d: Degraded, k: float = 0.02) -> np.ndarray:
    from deblur.wiener import wiener
    if "blur_length" not in d.params:
        return img
    return wiener(img, motion_psf(d.params["blur_length"], d.params["blur_angle"]), k=k)


def oracle_rectify(img: np.ndarray, d: Degraded) -> np.ndarray:
    if d.H is None:
        return img
    h, w = d.page_shape
    return cv2.warpPerspective(img, np.linalg.inv(d.H), (w, h), flags=cv2.INTER_CUBIC | cv2.WARP_FILL_OUTLIERS,
                               borderValue=255) if img.shape != (h, w) else img


def _canvas_shape(d: Degraded) -> tuple[int, int]:
    return d.params["canvas_shape"]


def oracle_deshadow(img: np.ndarray, d: Degraded) -> np.ndarray:
    """Divide by the true illumination, mapped into the image's current geometry (page or canvas)."""
    if d.illum is None:
        return img
    L = d.illum
    if d.H is not None and tuple(img.shape) == tuple(_canvas_shape(d)):  # still in camera geometry
        L = cv2.warpPerspective(L, d.H, img.shape[::-1], flags=cv2.INTER_LINEAR, borderValue=1.0)
    elif img.shape != L.shape:  # rectified by an estimated homography: page geometry, other size
        L = cv2.resize(L, img.shape[::-1], interpolation=cv2.INTER_LINEAR)
    return np.clip(np.rint(img.astype(np.float32) / np.maximum(L, 0.05)), 0, 255).astype(np.uint8)
