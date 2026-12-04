"""Draw measured directions on a new RGB using labels read from a measurement CSV."""
import argparse
import csv
import json
import math
import os
from pathlib import Path

from PIL import ImageDraw, ImageFont

from rgb_io import load_image, pair, pixel, save_new_png


def read_dimensions(path):
    rows = {}
    with open(path, encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"ID", "对象", "测量项", "数值", "单位", "依据", "来源", "测量基准"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("CSV needs the headers in references/materials.md")
        for row in reader:
            key = row["ID"].strip()
            if not key or key in rows:
                raise ValueError(f"blank or duplicate measurement ID: {key}")
            rows[key] = row
    return rows


def label_for(row):
    status = row["依据"].strip()
    value = row["数值"].strip()
    unit = row["单位"].strip()
    if not value or not unit or any(word in status + value for word in ("待测", "待确认")):
        raise ValueError(f"{row['ID']} lacks a confirmed value or unit")
    if not status or not row["来源"].strip():
        raise ValueError(f"{row['ID']} needs a source and evidence type")
    qualification = f"（{status}）" if any(s in status for s in ("估", "推算", "模型")) else ""
    return f"{row['对象']} {row['测量项']}  {value} {unit}{qualification}"


def get_font(path, size):
    candidates = [path] if path else [
        str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msyh.ttc"),
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    raise ValueError("supply a font supporting the label language using --font")


def draw_measure(draw, mark, size, width):
    a, b = pixel(mark["a"], size), pixel(mark["b"], size)
    ox, oy = pair(mark.get("offset", [0, 0]), "offset")
    start = pixel([mark["a"][0] + ox, mark["a"][1] + oy], size)
    end = pixel([mark["b"][0] + ox, mark["b"][1] + oy], size)
    length = math.dist(start, end)
    if length < 4:
        raise ValueError("measurement endpoints are too close together")
    gold, dark = "#FFE184", "#192935"
    for original, shifted in ((a, start), (b, end)):
        draw.line([original, shifted], fill=dark, width=width + 1)
        draw.line([original, shifted], fill=gold, width=max(1, width - 1))
    draw.line([start, end], fill=dark, width=width + 3)
    draw.line([start, end], fill=gold, width=width)
    head = min(length * 0.22, max(7, width * 4))
    for tip, other in ((start, end), (end, start)):
        dx = (other[0] - tip[0]) / length
        dy = (other[1] - tip[1]) / length
        base = (tip[0] + dx * head, tip[1] + dy * head)
        wing = head * 0.42
        draw.polygon([tip, (base[0]-dy*wing, base[1]+dx*wing),
                      (base[0]+dy*wing, base[1]-dx*wing)], fill=gold)


def draw_label(draw, xy, text, font, size):
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    pad = max(3, font.size // 4)
    width, height = right - left + 2 * pad, bottom - top + 2 * pad
    if width > size[0] or height > size[1]:
        raise ValueError("label too large for image; use --font-size or a shorter measurement name")
    x = max(0, min(size[0] - width, xy[0] - width // 2))
    y = max(0, min(size[1] - height, xy[1] - height // 2))
    draw.rounded_rectangle([x, y, x+width-1, y+height-1], pad, fill="#192935")
    draw.text((x+pad-left, y+pad-top), text, font=font, fill="white")


def annotate(args):
    photo = load_image(args.image)
    rows = read_dimensions(args.csv)
    spec = json.loads(Path(args.layout).read_text(encoding="utf-8-sig"))
    if spec.get("image") != Path(args.image).name:
        raise ValueError("layout image must match the input filename")
    if not isinstance(spec.get("marks"), list) or not spec["marks"]:
        raise ValueError("supply at least one mark")
    font = get_font(args.font, args.font_size or max(12, round(min(photo.size) / 33)))
    draw = ImageDraw.Draw(photo)
    labels = []
    for mark in spec["marks"]:
        row = rows[mark["id"]]
        labels.append((pixel(mark["label"], photo.size), label_for(row)))
        draw_measure(draw, mark, photo.size, max(2, font.size // 9))
    for xy, text in labels:
        draw_label(draw, xy, text, font, photo.size)
    save_new_png(photo, args.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("image", "csv", "layout", "output"):
        parser.add_argument(name)
    parser.add_argument("--font", help="TTF/OTF/TTC covering the label language")
    parser.add_argument("--font-size", type=int, help="label font size in pixels")
    try:
        annotate(parser.parse_args())
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
