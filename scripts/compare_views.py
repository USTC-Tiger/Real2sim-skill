"""Place reference photos and actual model renders side by side without stretching."""
import argparse
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from _common import digest, read_json, write_json


def font_path(explicit=None):
    if explicit:
        path = Path(explicit)
        if not path.is_file():
            raise FileNotFoundError(path)
        return str(path)
    for candidate in ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
                      "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                      "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
        if Path(candidate).is_file():
            return candidate
    return None


def load_image(path, crop):
    with Image.open(path) as original:
        rgba = original.convert("RGBA")
        background = Image.new("RGBA", rgba.size, "white")
        background.alpha_composite(rgba)
        image = background.convert("RGB")
    if crop is not None:
        if len(crop) != 4 or any(not isinstance(x, int) or isinstance(x, bool) for x in crop):
            raise ValueError("crop must contain four integer pixels")
        left, top, right, bottom = crop
        if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
            raise ValueError("crop is outside image bounds")
        image = image.crop(crop)
    return image


def compare(pairs_path, output, explicit_font=None):
    pairs_path = Path(pairs_path).resolve()
    output = Path(output).absolute()
    metadata_path = output.with_suffix(output.suffix + ".json")
    if output.exists() or metadata_path.exists():
        raise FileExistsError("Comparison output or metadata already exists")
    config = read_json(pairs_path)
    rows = config.get("pairs")
    if not isinstance(rows, list) or not rows:
        raise ValueError("pairs must be a non-empty list")
    selected_font = font_path(explicit_font)
    fonts = {size: ImageFont.truetype(selected_font, size) if selected_font else ImageFont.load_default(size=size)
             for size in [40, 26, 22]}
    sheet = Image.new("RGB", (1240, 170 + len(rows) * 650 + 45), (245, 246, 248))
    draw = ImageDraw.Draw(sheet)

    def fit_text(text, position, size, maximum):
        text = str(text)
        while text and draw.textlength(text, font=fonts[size]) > maximum:
            text = text[:-2] + "…" if len(text) > 2 else ""
        draw.text(position, text, font=fonts[size], fill=(35, 48, 65))

    fit_text(config.get("title", "Photo / model comparison"), (45, 28), 40, 1150)
    fit_text(config.get("note", "Left: reference. Right: actual model render. Aspect ratios preserved."),
             (45, 96), 22, 1150)
    result = {"pairs": [], "aspect_ratios_preserved": True, "font": selected_font,
              "input_manifest_sha256": digest(pairs_path), "model_authenticity_checked_by_this_tool": False}
    for row_index, row in enumerate(rows):
        top = 170 + row_index * 650
        fit_text(row.get("label", "View " + str(row_index + 1)), (45, top), 26, 1150)
        images, sources = [], []
        for key in ["reference", "render"]:
            raw = Path(row[key]).expanduser()
            path = raw if raw.is_absolute() else pairs_path.parent / raw
            path = path.resolve()
            image = load_image(path, row.get(key + "_crop"))
            images.append(image)
            sources.append({"source": row[key], "sha256": digest(path), "crop": row.get(key + "_crop"),
                            "cropped_size": list(image.size)})
        shared_height = min(470, *(math.floor(540 * im.height / im.width) for im in images))
        if shared_height < 1:
            raise ValueError("Image aspect ratio too extreme for the comparison layout")
        for column, image in enumerate(images):
            draw.rounded_rectangle((35 + column * 600, top + 48, 605 + column * 600, top + 600),
                                   radius=12, fill=(233, 235, 239))
            width = max(1, round(image.width * shared_height / image.height))
            resized = image.resize((width, shared_height), Image.Resampling.LANCZOS)
            sheet.paste(resized, (50 + column * 600 + (540 - width) // 2, top + 80 + (470 - shared_height) // 2))
            sources[column]["display_size"] = [width, shared_height]
        result["pairs"].append({"label": row.get("label"), "sources": sources})
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output)
    result["output_sha256"] = digest(output)
    write_json(metadata_path, result)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pairs", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--font", type=Path)
    args = p.parse_args()
    result = compare(args.pairs, args.output, args.font)
    print(json.dumps({"output": str(args.output), "rows": len(result["pairs"]), "aspect_ratios_preserved": True}))


if __name__ == "__main__":
    main()
