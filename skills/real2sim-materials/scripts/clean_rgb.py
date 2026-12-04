"""Clean an oriented RGB using a selected region and an explicit donor or background."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

from rgb_io import load_image, pixel, save_new_png


def read_selection(args, size):
    if args.mask:
        mask = load_image(args.mask, "L")
        if mask.size != size:
            raise ValueError("mask size must match the oriented source")
    else:
        shapes = json.loads(Path(args.polygons).read_text(encoding="utf-8-sig"))
        if not isinstance(shapes, list):
            raise ValueError("expected a list of polygons")
        mask = Image.new("L", size, 0)
        draw = ImageDraw.Draw(mask)
        for shape in shapes:
            if not isinstance(shape, list) or len(shape) < 3:
                raise ValueError("each polygon needs at least three points")
            draw.polygon([pixel(p, size) for p in shape], fill=255)
    if mask.getbbox() is None:
        raise ValueError("the selection is empty")
    return mask


def clean(args):
    photo = load_image(args.source)
    selection = read_selection(args, photo.size)
    if args.isolate:
        result = Image.composite(photo, Image.new("RGB", photo.size, "white"), selection)
    elif args.plate:
        plate = load_image(args.plate)
        if photo.size != plate.size:
            raise ValueError("register the plate to the oriented source dimensions first")
        result = Image.composite(plate, photo, selection)
    else:
        dx, dy = args.sample_shift
        left, top, right, bottom = selection.getbbox()
        donor = (left + dx, top + dy, right + dx, bottom + dy)
        if donor[0] < 0 or donor[1] < 0 or donor[2] > photo.width or donor[3] > photo.height:
            raise ValueError("sampled region extends outside the source")
        if not (dx or dy):
            raise ValueError("choose a different donor area")
        result = photo.copy()
        result.paste(photo.crop(donor), (left, top), selection.crop(selection.getbbox()))
    save_new_png(result, args.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("output")
    regions = parser.add_mutually_exclusive_group(required=True)
    regions.add_argument("--mask", help="oriented grayscale selection PNG")
    regions.add_argument("--polygons", help="JSON polygons in normalized image coordinates")
    method = parser.add_mutually_exclusive_group(required=True)
    method.add_argument("--plate", help="aligned clean plate at the same resolution")
    method.add_argument("--isolate", action="store_true", help="keep selection and whiten background")
    method.add_argument("--sample-shift", nargs=2, type=int, metavar=("DX", "DY"),
                        help="donor offset from target in pixels")
    try:
        clean(parser.parse_args())
    except (OSError, ValueError, TypeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
