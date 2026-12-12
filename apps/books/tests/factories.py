"""Test helpers."""

from __future__ import annotations

import io

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image


def image_upload(
    color: tuple[int, int, int] = (200, 30, 30),
    size: tuple[int, int] = (800, 1200),
    fmt: str = "PNG",
    name: str | None = None,
) -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format=fmt)
    ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}[fmt]
    return SimpleUploadedFile(name or f"cover.{ext}", buffer.getvalue(), content_type=f"image/{ext}")
