#!/usr/bin/env python3
"""Compose an untouched source photo and a small JSON-driven editorial panel."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageCms, ImageColor, ImageDraw, ImageFont, ImageOps

IVORY = "#F3F0E8"
MAX_SIDE = 2400
MAX_PIXELS = 40_000_000


def fail(message: str) -> None:
    raise ValueError(message)


def color(value: object, field: str) -> tuple[int, int, int]:
    if not isinstance(value, str):
        fail(f"{field} must be a hex color such as #667570")
    try:
        return ImageColor.getrgb(value)[:3]
    except ValueError:
        fail(f"{field} must be a valid color")


def fraction(value: object, field: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        fail(f"{field} must be a number from {low} to {high}")
    number = float(value)
    if not math.isfinite(number) or not low <= number <= high:
        fail(f"{field} must be a number from {low} to {high}")
    return number


def point_list(value: object, field: str) -> list[tuple[float, float]]:
    if not isinstance(value, list) or not 2 <= len(value) <= 128:
        fail(f"{field} must contain 2–128 normalized [x, y] points")
    points = []
    for i, item in enumerate(value):
        if not isinstance(item, list) or len(item) != 2:
            fail(f"{field}[{i}] must be [x, y]")
        points.append((fraction(item[0], field, 0, 1), fraction(item[1], field, 0, 1)))
    return points


def scene_data(data: object) -> dict:
    if not isinstance(data, dict):
        fail("design must be a JSON object")
    title = data.get("title")
    if not isinstance(title, str) or not 2 <= len(title.split()) <= 5:
        fail("title must contain 2–5 words")
    subtitle = data.get("subtitle", "")
    if not isinstance(subtitle, str) or (subtitle and not 3 <= len(subtitle.split()) <= 7):
        fail("subtitle must be absent or contain 3–7 words")
    align = data.get("title_align", "center")
    if align not in ("center", "left"):
        fail("title_align must be center or left")
    raw_marks = data.get("marks")
    if not isinstance(raw_marks, list) or not 1 <= len(raw_marks) <= 24:
        fail("marks must contain 1–24 entries")
    marks = []
    for i, raw in enumerate(raw_marks):
        field = f"marks[{i}]"
        if not isinstance(raw, dict):
            fail(f"{field} must be an object")
        kind = raw.get("kind")
        mark = {"kind": kind, "color": color(raw.get("color"), f"{field}.color")}
        if kind in ("line", "polygon"):
            mark["points"] = point_list(raw.get("points"), f"{field}.points")
            if kind == "polygon" and len(mark["points"]) < 3:
                fail(f"{field} polygon needs at least 3 points")
            if kind == "line":
                mark["weight"] = fraction(raw.get("weight"), f"{field}.weight", 0.001, 0.1)
        elif kind == "ellipse":
            box = raw.get("box")
            if not isinstance(box, list) or len(box) != 4:
                fail(f"{field}.box must be normalized [x, y, width, height]")
            x, y, w, h = (fraction(v, f"{field}.box", 0, 1) for v in box)
            if w == 0 or h == 0 or x + w > 1 or y + h > 1:
                fail(f"{field}.box must have positive size and stay inside the motif")
            mark["box"] = (x, y, w, h)
        else:
            fail(f"{field}.kind must be line, polygon, or ellipse")
        marks.append(mark)
    raw_box = data.get("motif_box", [0.29, 0.25, 0.42, 0.40])
    if not isinstance(raw_box, list) or len(raw_box) != 4:
        fail("motif_box must be normalized [x, y, width, height]")
    x, y, w, h = (fraction(v, "motif_box", 0, 1) for v in raw_box)
    if w <= 0 or h <= 0 or x < 0.05 or x + w > 0.95 or y < 0.05 or y + h > 0.72:
        fail("motif_box must stay within 5% side margins and above 72% panel height")
    photo_fraction = data.get("photo_fraction")
    if photo_fraction is not None:
        photo_fraction = fraction(photo_fraction, "photo_fraction", 0.30, 0.75)
    title_color = color(data["title_color"], "title_color") if "title_color" in data else None
    return {"title": title, "subtitle": subtitle, "align": align, "marks": marks,
            "motif": (x, y, w, h), "photo_fraction": photo_fraction, "title_color": title_color}


def source_image(path: Path) -> Image.Image:
    with Image.open(path) as opened:
        if getattr(opened, "n_frames", 1) != 1:
            fail("source must be a still image")
        if opened.width * opened.height > MAX_PIXELS:
            fail(f"source exceeds the {MAX_PIXELS:,}-pixel safety limit")
        image = ImageOps.exif_transpose(opened)
        if image.mode in ("RGBA", "LA") or "transparency" in image.info:
            fail("source must be opaque; provide an RGB JPEG or PNG")
        profile = image.info.get("icc_profile")
        if profile:
            try:
                from io import BytesIO
                src_profile = ImageCms.ImageCmsProfile(BytesIO(profile))
                dst_profile = ImageCms.createProfile("sRGB")
                image = ImageCms.profileToProfile(image, src_profile, dst_profile, outputMode="RGB")
            except Exception as exc:
                fail(f"could not interpret embedded color profile: {exc}")
        else:
            image = image.convert("RGB")
        if max(image.size) > MAX_SIDE:
            image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
        return image.copy()


def font_path(explicit: str | None, italic: bool = False) -> str:
    candidates = [explicit] if explicit else []
    if sys.platform == "win32":
        candidates += [r"C:\Windows\Fonts\georgiai.ttf" if italic else r"C:\Windows\Fonts\georgia.ttf",
                       r"C:\Windows\Fonts\cambriai.ttf" if italic else r"C:\Windows\Fonts\cambria.ttc"]
    elif sys.platform == "darwin":
        candidates += ["/System/Library/Fonts/Supplemental/Georgia Italic.ttf" if italic else
                       "/System/Library/Fonts/Supplemental/Georgia.ttf"]
    else:
        candidates += ["/usr/share/fonts/truetype/liberation2/LiberationSerif-Italic.ttf" if italic else
                       "/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf",
                       "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    fail("no serif font found; pass --font and, if needed, --italic-font")


def draw_panel(panel: Image.Image, scene: dict, regular: str, italic: str) -> None:
    draw = ImageDraw.Draw(panel)
    pw, ph = panel.size
    mx, my, mw, mh = scene["motif"]
    left, top = mx * pw, my * ph
    box_w, box_h = mw * pw, mh * ph

    def xy(point: tuple[float, float]) -> tuple[float, float]:
        return left + point[0] * box_w, top + point[1] * box_h

    dark = scene["title_color"] or min((m["color"] for m in scene["marks"]),
                                       key=lambda c: 0.2126*c[0] + 0.7152*c[1] + 0.0722*c[2])
    if 0.2126*dark[0] + 0.7152*dark[1] + 0.0722*dark[2] > 142:
        dark = tuple(round(channel * 0.48) for channel in dark)
    for mark in scene["marks"]:
        if mark["kind"] == "line":
            width = max(2, round(mark["weight"] * min(box_w, box_h)))
            draw.line([xy(p) for p in mark["points"]], fill=mark["color"], width=width, joint="curve")
        elif mark["kind"] == "polygon":
            draw.polygon([xy(p) for p in mark["points"]], fill=mark["color"])
        else:
            x, y, w, h = mark["box"]
            draw.ellipse((left+x*box_w, top+y*box_h, left+(x+w)*box_w, top+(y+h)*box_h),
                         fill=mark["color"])

    title_size = max(22, round(min(pw, ph) * 0.050))
    title_font = ImageFont.truetype(regular, title_size)
    subtitle_font = ImageFont.truetype(italic, max(15, round(title_size * 0.40)))
    padding = 0.075 * pw
    anchor = "ls" if scene["align"] == "left" else "ms"
    x = padding if scene["align"] == "left" else pw / 2
    baseline = ph * (0.875 if scene["subtitle"] else 0.91)
    draw.text((x, baseline), scene["title"], font=title_font, fill=dark, anchor=anchor)
    if scene["subtitle"]:
        draw.text((x, baseline + title_size * 0.85), scene["subtitle"], font=subtitle_font,
                  fill=tuple(round(v * 0.72 + 243 * 0.28) for v in dark), anchor=anchor)


def compose(source: Path, design: Path, output: Path, regular: str, italic: str | None) -> None:
    if output.exists():
        fail(f"output already exists; choose a new path: {output}")
    if not source.is_file() or not design.is_file():
        fail("source photo and design JSON must both exist")
    with design.open("r", encoding="utf-8-sig") as handle:
        scene = scene_data(json.load(handle))
    photo = source_image(source)
    pw, ph = photo.size
    fraction_height = scene["photo_fraction"] or (0.61 if ph >= pw else 0.46)
    panel_height = max(480, round(ph * (1 - fraction_height) / fraction_height))
    panel = Image.new("RGB", (pw, panel_height), IVORY)
    draw_panel(panel, scene, regular, italic or regular)
    canvas = Image.new("RGB", (pw, ph + panel_height), IVORY)
    canvas.paste(photo, (0, 0))
    canvas.paste(panel, (0, ph))
    output.parent.mkdir(parents=True, exist_ok=True)
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    canvas.save(output, format="PNG", optimize=True, icc_profile=srgb)
    print(f"Created {output} ({canvas.width} × {canvas.height})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("design", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", help="path to a serif TrueType/OpenType font")
    parser.add_argument("--italic-font", help="path to an italic serif font")
    args = parser.parse_args()
    try:
        regular = font_path(args.font)
        italic = font_path(args.italic_font, italic=True) if args.italic_font else regular
        compose(args.source, args.design, args.output, regular, italic)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
