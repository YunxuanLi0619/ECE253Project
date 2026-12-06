"""Stage 5 comparison methods, improved versions and the pipeline runner (small synthetic images, no OCR)."""
import cv2
import numpy as np
import pytest
from skimage.metrics import peak_signal_noise_ratio as psnr

from deblur.adaptive import deblur_adaptive, estimate_motion_tiles, noise_sigma
from deblur.richardson_lucy import richardson_lucy
from deblur.wiener import motion_psf
from perspective.hough_ransac import find_page_hough, ransac_line
from perspective.robust import deskew_angle, find_page_robust
from pipeline.steps import parse, run
from shadow.background_division import text_height
from shadow.illumination import homomorphic, msr, ssr
from test_methods import text_like


def tilted_page(seed=0, size=900):
    rng = np.random.default_rng(seed)
    page = np.full((400, 300), 235, np.uint8)
    for _ in range(150):
        y, x = rng.integers(20, 380), rng.integers(20, 260)
        cv2.rectangle(page, (int(x), int(y)), (int(x + rng.integers(4, 30)), int(y + 3)), 30, -1)
    canvas = np.full((size, size), 35, np.uint8)
    src = np.float32([[0, 0], [299, 0], [299, 399], [0, 399]])
    dst = np.float32([[300, 180], [620, 210], [680, 700], [230, 660]])
    H = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(page, H, (size, size))
    mask = cv2.warpPerspective(np.ones_like(page), H, (size, size))
    canvas[mask > 0] = warped[mask > 0]
    return canvas, dst


def blurred(psf, seed=2):
    f = text_like()
    g = cv2.filter2D(f.astype(np.float32), -1, psf, borderType=cv2.BORDER_REFLECT)
    return f, np.clip(g + np.random.default_rng(seed).normal(0, 1, f.shape), 0, 255).astype(np.uint8)


def test_richardson_lucy_restores_known_blur():
    psf = motion_psf(11, 0)
    f, g = blurred(psf)
    assert psnr(f, richardson_lucy(g, psf, iterations=20)) > psnr(f, g) + 2


def test_rl_more_iterations_sharper_than_one():
    psf = motion_psf(11, 0)
    f, g = blurred(psf)
    assert psnr(f, richardson_lucy(g, psf, iterations=20)) > psnr(f, richardson_lucy(g, psf, iterations=1))


def test_noise_sigma_tracks_added_noise():
    base = np.full((400, 400), 128, np.float32)
    for s in (2.0, 5.0):
        g = np.clip(base + np.random.default_rng(0).normal(0, s, base.shape), 0, 255)
        assert noise_sigma(g.astype(np.uint8)) == pytest.approx(s, rel=0.2)


def test_adaptive_deblur_skips_sharp_image_and_restores_blurred():
    f = text_like((1100, 1100))
    out, info = deblur_adaptive(f, gate_z=-40)  # peak shallower than the gate: left alone
    assert info["skipped"] and out is f
    psf = motion_psf(13, 0)
    g = np.clip(cv2.filter2D(f.astype(np.float32), -1, psf, borderType=cv2.BORDER_REFLECT), 0, 255).astype(np.uint8)
    length, angle, z = estimate_motion_tiles(g, tile=1024, grid=1)
    assert abs(length - 13) <= 2 and z < -6
    out, info = deblur_adaptive(g, gate_z=-6, k=0.01)
    assert not info["skipped"] and psnr(f, out) > psnr(f, g)


@pytest.mark.parametrize("fn", [homomorphic, ssr, msr])
def test_illumination_methods_flatten_a_gradient(fn):
    f = text_like().astype(np.float32)
    shade = np.linspace(0.35, 1.0, f.shape[1])[None, :]
    g = (f * shade).astype(np.uint8)
    out = fn(g).astype(np.float32)
    paper = out[f > 200]
    left, right = paper.reshape(-1)[: paper.size // 2], paper.reshape(-1)[paper.size // 2:]
    # paper brightness left vs right differs far less than in the input (0.35 vs 1.0)
    cols = [out[:, :100][f[:, :100] > 200].mean(), out[:, -100:][f[:, -100:] > 200].mean()]
    assert abs(cols[0] - cols[1]) < 40


def test_text_height_of_known_glyphs():
    img = np.full((1200, 1200), 230, np.uint8)
    for y in range(60, 1140, 60):
        for x in range(40, 1150, 30):
            cv2.rectangle(img, (x, y), (x + 14, y + 24), 20, 2)
    assert text_height(img) == pytest.approx(25, abs=3)


def test_ransac_line_ignores_outliers():
    rng = np.random.default_rng(0)
    xs = np.arange(200.0)
    pts = np.column_stack([xs, 0.5 * xs + 10 + rng.normal(0, 0.5, 200)])
    pts = np.vstack([pts, rng.uniform(0, 200, (80, 2))])
    l, n = ransac_line(pts)
    slope = -l[0] / l[1]
    assert slope == pytest.approx(0.5, abs=0.02) and n >= 180


def test_hough_and_robust_find_tilted_page():
    canvas, dst = tilted_page()
    c, cov = find_page_hough(canvas)
    assert c is not None and np.abs(c - dst).max() < 8 and cov > 0.8
    c2, how = find_page_robust(canvas)
    assert c2 is not None and np.abs(c2 - dst).max() < 8 and how.startswith("fused")


def test_deskew_recovers_rotation():
    img = np.full((800, 800), 235, np.uint8)
    for y in range(100, 700, 25):
        cv2.line(img, (100, y), (700, y), 20, 4)
    rot = cv2.warpAffine(img, cv2.getRotationMatrix2D((400, 400), -6, 1.0), (800, 800), borderValue=235)
    assert deskew_angle(rot) == pytest.approx(6, abs=1)


def test_step_spec_parsing_and_none():
    assert parse('wiener{"k": 0.01}') == ("wiener", {"k": 0.01})
    assert parse("persp") == ("persp", {})
    g = np.zeros((4, 4), np.uint8)
    assert run("none", g)[0] is g


def test_pipeline_prefix_cache(monkeypatch):
    from eval import pipeline as P
    calls = []
    monkeypatch.setattr(P, "run_step", lambda s, img: (calls.append(s) or img + 1, {"s": s}))
    out = P.run_pipelines(np.zeros(2), {"A": ["x", "y"], "B": ["x", "z"], "C": []})
    assert calls == ["x", "y", "z"]
    assert out["A"][0].tolist() == [2, 2] and out["C"][0].tolist() == [0, 0]
    assert [i["s"] for i in out["B"][1]] == ["x", "z"]


def test_page_mask_ignores_text_block_on_full_frame_page():
    """Regression: a rectified page fills the frame; its text block must not be taken for the page
    (whitening 'outside' it deleted the text)."""
    from shadow.background_division import page_mask
    page = np.full((900, 700), 235, np.uint8)
    page[150:750, 100:600] = 200  # a darker text block on white margins
    rng = np.random.default_rng(0)
    for _ in range(400):
        y, x = rng.integers(160, 740), rng.integers(110, 570)
        cv2.rectangle(page, (int(x), int(y)), (int(x + 20), int(y + 3)), 25, -1)
    assert page_mask(page) is None


def test_page_mask_keeps_page_on_dark_background():
    from shadow.background_division import page_mask
    canvas, dst = tilted_page()
    m = page_mask(canvas)
    assert m is not None and m[int(dst[:, 1].mean()), int(dst[:, 0].mean())] == 255 and m[5, 5] == 0
