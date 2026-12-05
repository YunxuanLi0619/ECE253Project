import cv2
import numpy as np

from shadow.methods import division_only, division_sauvola, on_page, text_height
from shadow.run import bag_of_words_error


def _page(h=900, w=700, glyph=24):
    """White paper with rows of dark glyph-sized blocks, like lines of text."""
    img = np.full((h, w), 235, np.uint8)
    for y in range(60, h - 60, 2 * glyph):
        for x in range(50, w - 50, glyph):
            cv2.rectangle(img, (x, y), (x + glyph // 2, y + glyph), 30, 3)
    return img


def _hard_shadow(img, depth=0.6):
    L = np.ones(img.shape, np.float32)
    L[:, img.shape[1] // 2:] = 1 - depth
    return (img * L).astype(np.uint8)


def test_division_restores_paper_under_shadow():
    shaded = _hard_shadow(_page())
    out = division_only(shaded, kernel=51)
    lit, dark = out[20:40, 20:300], out[20:40, 400:680]    # blank paper strips either side
    assert abs(int(np.median(lit)) - int(np.median(dark))) <= 5


def test_sauvola_output_is_binary_with_white_paper():
    out = division_sauvola(_hard_shadow(_page()), kernel=51, window=31)
    assert set(np.unique(out)) <= {0, 255}
    assert np.median(out) == 255


def test_on_page_fills_outside_with_output_paper_tone():
    img = np.full((200, 200), 20, np.uint8)                # dark desk
    img[40:160, 40:160] = 180                              # grey paper
    mask = np.zeros_like(img)
    mask[40:160, 40:160] = 255
    out = on_page(lambda x: x, img, mask)
    assert out[0, 0] == 180 and out[100, 100] == 180       # desk becomes paper, not pure white


def test_text_height_tracks_glyph_size():
    assert 18 <= text_height(_page(glyph=24)) <= 30
    assert 36 <= text_height(_page(h=3000, w=2200, glyph=48)) <= 60


def test_bag_of_words_error_ignores_order():
    assert bag_of_words_error("a b c d", "d c b a") == 0
    assert bag_of_words_error("a b", "x y") == 1
