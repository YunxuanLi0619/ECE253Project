"""Stage 2 prototypes on small synthetic images (no OCR)."""
import cv2
import numpy as np
import pytest

from deblur.psf_estimate import estimate_motion
from deblur.wiener import blur, motion_psf, wiener
from perspective.contour_homography import order_corners, rectify
from shadow.background_division import remove_shadow


def text_like(shape=(512, 512), seed=0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = np.full(shape, 235, np.float32)
    for _ in range(300):
        y, x = rng.integers(10, shape[0] - 10), rng.integers(10, shape[1] - 20)
        cv2.rectangle(img, (int(x), int(y)), (int(x + rng.integers(3, 15)), int(y + 2)), 20, -1)
    return img.astype(np.uint8)


def test_psf_is_normalized_and_oriented():
    psf = motion_psf(15, 0)
    assert psf.sum() == pytest.approx(1.0)
    assert psf[psf.shape[0] // 2].sum() == pytest.approx(1.0)  # all mass on the centre row


@pytest.mark.parametrize("length,angle", [(15, 0), (21, 90), (17, 45)])
def test_cepstrum_recovers_motion(length, angle):
    g = blur(text_like(), motion_psf(length, angle)) + np.random.default_rng(1).normal(0, 1, (512, 512))
    est_len, est_ang = estimate_motion(g)
    assert abs(est_len - length) <= 2.5
    assert min(abs(est_ang - angle), 180 - abs(est_ang - angle)) <= 5


def test_wiener_with_known_psf_beats_the_blurred_image():
    from skimage.metrics import peak_signal_noise_ratio as psnr
    f = text_like()
    psf = motion_psf(15, 30)
    # non-circular forward model, as in a real photo
    g = cv2.filter2D(f.astype(np.float32), -1, psf, borderType=cv2.BORDER_REFLECT)
    g = np.clip(g + np.random.default_rng(2).normal(0, 1, f.shape), 0, 255).astype(np.uint8)
    assert psnr(f, wiener(g, psf, k=0.005)) > psnr(f, g) + 3


def test_rectify_recovers_a_tilted_page():
    page = np.full((400, 300), 240, np.uint8)
    canvas = np.full((800, 800), 30, np.uint8)
    src = np.float32([[0, 0], [299, 0], [299, 399], [0, 399]])
    dst = np.float32([[250, 150], [560, 190], [600, 640], [200, 600]])
    H = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(page, H, (800, 800), borderValue=30)
    mask = cv2.warpPerspective(np.ones_like(page), H, (800, 800))
    canvas[mask > 0] = warped[mask > 0]
    res = rectify(canvas)
    assert res.found
    assert np.abs(res.corners - dst).max() < 6
    assert res.image.mean() > 220  # only paper left


def test_rectify_returns_input_when_no_page():
    flat = np.full((300, 300), 128, np.uint8)
    res = rectify(flat)
    assert not res.found and res.image is flat


def test_order_corners():
    pts = np.float32([[10, 90], [90, 10], [10, 10], [90, 90]])
    assert order_corners(pts).tolist() == [[10, 10], [90, 10], [90, 90], [10, 90]]


def test_background_division_removes_a_shadow_gradient():
    f = text_like()
    light = np.linspace(0.35, 1.0, f.shape[1], dtype=np.float32)[None, :]
    shaded = (f * light).astype(np.uint8)
    out = remove_shadow(shaded, kernel=31, window=25)
    paper = f > 200
    # paper turns white and text black on both the dark and the bright side
    assert (out[paper] == 255).mean() > 0.97
    assert (out[f < 50] == 0).mean() > 0.9


def test_psf_length_is_rounded():
    assert np.array_equal(motion_psf(9.4, 30), motion_psf(9, 30))
    row = motion_psf(9, 0)[4]
    assert (row > 0.01).sum() == 9
