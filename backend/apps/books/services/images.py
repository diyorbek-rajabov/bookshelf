"""Cover image processing: validation, thumbnails and spine colours.

Everything here works on file-like objects so it can be used both with
freshly uploaded files (not yet stored) and with files already in storage.
"""

from __future__ import annotations

import colorsys
import io
import uuid
from typing import IO

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS: dict[str, str] = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
ALLOWED_EXTENSIONS = ("jpg", "jpeg", "png", "webp")
MAX_COVER_BYTES = 5 * 1024 * 1024
MAX_COVER_PIXELS = 40_000_000  # ~6300 x 6300: anything bigger is not a book cover
THUMB_WIDTH = 400
THUMB_QUALITY = 82

INK = "#1C1B19"
WHITE = "#FFFFFF"
FALLBACK_SPINE = "#8A8378"


# ---------------------------------------------------------------------------
# Opening & validating
# ---------------------------------------------------------------------------
def _rewind(fp: IO[bytes]) -> None:
    if hasattr(fp, "seek"):
        fp.seek(0)


def detect_format(fp: IO[bytes]) -> str:
    """Return the real image format by inspecting the bytes (not the name)."""
    _rewind(fp)
    try:
        with Image.open(fp) as img:
            fmt = img.format or ""
            width, height = img.size
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValidationError(_("Upload a valid JPG, PNG or WebP image."), code="invalid_image") from exc
    finally:
        _rewind(fp)
    if fmt not in ALLOWED_FORMATS:
        raise ValidationError(_("Only JPG, PNG and WebP images are allowed."), code="invalid_format")
    if width * height > MAX_COVER_PIXELS:
        raise ValidationError(_("The image is too large in pixels."), code="too_many_pixels")
    return fmt


def validate_cover(file) -> None:
    """Model-field validator: size limit + content-based type check."""
    size = getattr(file, "size", None)
    if size is not None and size > MAX_COVER_BYTES:
        raise ValidationError(
            _("The cover must be at most %(limit)s MB."),
            code="file_too_large",
            params={"limit": MAX_COVER_BYTES // (1024 * 1024)},
        )
    detect_format(file)


def open_rgb(fp: IO[bytes]) -> Image.Image:
    """Open an image, honour EXIF orientation and flatten it onto white RGB."""
    _rewind(fp)
    with Image.open(fp) as img:
        img = ImageOps.exif_transpose(img)
        img.load()
    _rewind(fp)
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return img.convert("RGB")


def random_filename(ext: str) -> str:
    return f"{uuid.uuid4().hex}.{ext.lower().lstrip('.')}"


# ---------------------------------------------------------------------------
# Thumbnail
# ---------------------------------------------------------------------------
def make_thumbnail(fp: IO[bytes], width: int = THUMB_WIDTH) -> ContentFile:
    """Return a WebP thumbnail ``width`` px wide (never upscaled)."""
    img = open_rgb(fp)
    if img.width > width:
        height = round(img.height * width / img.width)
        img = img.resize((width, height), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    img.save(buffer, format="WEBP", quality=THUMB_QUALITY, method=6)
    return ContentFile(buffer.getvalue(), name=random_filename("webp"))


# ---------------------------------------------------------------------------
# Colours
# ---------------------------------------------------------------------------
def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def relative_luminance(hex_color: str) -> float:
    """WCAG 2.x relative luminance."""

    def channel(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = hex_to_rgb(hex_color)
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = relative_luminance(a), relative_luminance(b)
    lighter, darker = max(la, lb), min(la, lb)
    return (lighter + 0.05) / (darker + 0.05)


def pick_text_color(background: str) -> str:
    """Ink or white, whichever has the higher contrast against ``background``."""
    return WHITE if contrast_ratio(background, WHITE) >= contrast_ratio(background, INK) else INK


def extract_dominant_color(fp: IO[bytes]) -> str:
    """Find the cover's dominant colour.

    The image is shrunk and quantised to a small palette; each palette colour
    is scored by how much of the image it covers, with a bonus for saturation
    so that a big flat white margin does not win over the actual artwork.
    """
    img = open_rgb(fp)
    img.thumbnail((96, 96))
    quantised = img.quantize(colors=6, method=Image.Quantize.MEDIANCUT)
    palette = quantised.getpalette() or []
    counts = quantised.getcolors() or []

    best_rgb: tuple[int, int, int] | None = None
    best_score = -1.0
    for count, index in counts:
        rgb = tuple(palette[index * 3 : index * 3 + 3])
        if len(rgb) != 3:
            continue
        _h, lightness, saturation = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
        # Near-white / near-black backgrounds are penalised but still possible.
        extremity = 0.35 if lightness > 0.94 or lightness < 0.05 else 1.0
        score = count * (0.6 + saturation) * extremity
        if score > best_score:
            best_score, best_rgb = score, rgb  # type: ignore[assignment]
    return rgb_to_hex(best_rgb) if best_rgb else FALLBACK_SPINE
