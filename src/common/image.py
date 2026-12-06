"""Image I/O shared by the preprocessing methods: photos are read upright (EXIF) as 8-bit grayscale."""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps


def load_gray(path: str | Path) -> np.ndarray:
    """uint8 grayscale, turned upright by the EXIF orientation tag (the file is not modified)."""
    with Image.open(path) as img:
        return np.asarray(ImageOps.exif_transpose(img).convert("L"))


def save(path: str | Path, img: np.ndarray) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), img):
        raise OSError(f"cannot write {path}")


def to_uint8(img: np.ndarray) -> np.ndarray:
    return np.clip(np.rint(img), 0, 255).astype(np.uint8)
