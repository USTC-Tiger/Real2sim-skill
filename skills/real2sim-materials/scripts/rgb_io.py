"""Shared image coordinates and non-destructive PNG output."""
import math
from pathlib import Path

from PIL import Image, ImageOps


def load_image(path, mode="RGB"):
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert(mode)


def pair(value, name):
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError(f"{name} requires two coordinates")
    for v in value:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"{name} contains an invalid coordinate")
    return tuple(value)


def pixel(value, size):
    x, y = pair(value, "point")
    if not (0 <= x <= 1 and 0 <= y <= 1):
        raise ValueError(f"coordinate outside image: {value}")
    return round(x * (size[0] - 1)), round(y * (size[1] - 1))


def save_new_png(image, path):
    path = Path(path)
    if path.suffix.lower() != ".png":
        raise ValueError("choose a new PNG output file")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        try:
            image.save(stream, format="PNG")
        except BaseException:
            stream.close()
            path.unlink()
            raise
