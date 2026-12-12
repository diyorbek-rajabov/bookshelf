"""Pillow-drawn placeholder covers for seed data (no copyrighted artwork)."""

from __future__ import annotations

import io
from pathlib import Path

from django.core.files.base import ContentFile
from PIL import Image, ImageDraw, ImageFont

from . import images

FONT_PATH = Path(__file__).resolve().parent / "assets" / "NotoSerif-SemiBold-latin.ttf"
COVER_SIZE = (600, 900)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(str(FONT_PATH), size)
    except OSError:  # pragma: no cover - font file missing
        return ImageFont.load_default(size=size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def make_cover(title: str, author: str, color: str) -> ContentFile:
    """Solid background, framed serif title and author; returns a PNG."""
    width, height = COVER_SIZE
    fg = images.hex_to_rgb(images.pick_text_color(color))
    img = Image.new("RGB", COVER_SIZE, images.hex_to_rgb(color))
    draw = ImageDraw.Draw(img)

    margin = 48
    draw.rectangle((margin - 18, margin - 18, width - margin + 18, height - margin + 18), outline=fg, width=2)

    size = 64
    title_font = _font(size)
    lines = _wrap(draw, title, title_font, width - 2 * margin - 20)
    while len(lines) > 4 and size > 34:
        size -= 6
        title_font = _font(size)
        lines = _wrap(draw, title, title_font, width - 2 * margin - 20)

    y = 190
    for line in lines:
        line_width = draw.textlength(line, font=title_font)
        draw.text(((width - line_width) / 2, y), line, font=title_font, fill=fg)
        y += int(size * 1.25)

    draw.line((width / 2 - 40, y + 30, width / 2 + 40, y + 30), fill=fg, width=2)

    author_font = _font(30)
    author_width = draw.textlength(author, font=author_font)
    draw.text(((width - author_width) / 2, height - 170), author, font=author_font, fill=fg)

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return ContentFile(buffer.getvalue(), name="cover.png")
