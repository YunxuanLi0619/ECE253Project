"""Registry of preprocessing steps. Each step maps a uint8 grayscale image to (image, info).

A step name may carry parameters as `name{"k": 0.01}` (JSON after the name); `parse` splits them.
The defaults here are the tuned values (stage 5, tuning split only); sweeps pass explicit parameters."""
import json
from typing import Callable

import numpy as np

Step = Callable[..., tuple[np.ndarray, dict]]
REGISTRY: dict[str, Step] = {}


def step(name: str):
    def deco(fn):
        REGISTRY[name] = fn
        return fn
    return deco


def parse(spec: str) -> tuple[str, dict]:
    i = spec.find("{")
    return (spec, {}) if i < 0 else (spec[:i], json.loads(spec[i:]))


def run(spec: str, gray: np.ndarray) -> tuple[np.ndarray, dict]:
    name, params = parse(spec)
    return REGISTRY[name](gray, **params)


# ---------- perspective ----------
@step("persp")
def _persp(g, **kw):
    from perspective.contour_homography import rectify
    r = rectify(g)
    return r.image, {"corners_found": r.found}


@step("persp_hough")
def _persp_hough(g, **kw):
    from perspective.hough_ransac import rectify_hough
    r = rectify_hough(g, **kw)
    return r.image, {"corners_found": r.found}


@step("persp_robust")
def _persp_robust(g, **kw):
    from perspective.robust import rectify_robust
    r, how = rectify_robust(g)
    return r.image, {"corners_found": r.found, "how": how}


# ---------- shadow ----------
@step("shadow")
def _shadow(g, **kw):
    from shadow.background_division import remove_shadow
    return remove_shadow(g, **kw), {}


@step("shadow_aplus")
def _shadow_aplus(g, mask_page=True, **kw):
    """Teammate's A+ (branch shadow): division + Sauvola on the detected page only; outside the page
    is filled with paper tone before dividing. mask_page=False is plain A (page already cropped)."""
    from shadow.methods import division_sauvola_page
    return division_sauvola_page(g, mask_page=mask_page, **kw), {}


@step("shadow_adaptive")
def _shadow_adaptive(g, **kw):
    from shadow.background_division import remove_shadow_adaptive
    out, info = remove_shadow_adaptive(g, **kw)
    return out, info


def _illum(fn_name):
    def f(g, binarize=True, k=0.2, window=None, **kw):
        from shadow import illumination as il
        flat = getattr(il, fn_name)(g, **kw)
        return il.finish(g, flat, binarize=binarize, window=window, k=k), {}
    return f


for _n in ("homomorphic", "ssr", "msr"):
    REGISTRY[_n] = _illum(_n)


# ---------- blur ----------
@step("wiener")
def _wiener(g, k=0.02, **kw):
    from deblur.psf_estimate import estimate_motion
    from deblur.wiener import motion_psf, wiener
    length, angle = estimate_motion(g)
    return wiener(g, motion_psf(length, angle), k=k), {"psf_length": round(length, 1), "psf_angle": round(angle, 1)}


@step("rl")
def _rl(g, iterations=40, **kw):  # 40 = best of 3..40 on the tuning split
    from deblur.psf_estimate import estimate_motion
    from deblur.richardson_lucy import richardson_lucy
    from deblur.wiener import motion_psf
    length, angle = estimate_motion(g)
    return richardson_lucy(g, motion_psf(length, angle), iterations=iterations), \
        {"psf_length": round(length, 1), "psf_angle": round(angle, 1)}


@step("wiener_adaptive")
def _wiener_adaptive(g, **kw):
    from deblur.adaptive import deblur_adaptive
    return deblur_adaptive(g, **kw)


@step("none")
def _none(g, **kw):
    return g, {}
