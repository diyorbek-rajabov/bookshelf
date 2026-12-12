from __future__ import annotations

from pathlib import Path

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from PIL import Image

from apps.books.models import SPINE_MAX_WIDTH, SPINE_MIN_WIDTH, Book
from apps.books.services import images

from .factories import image_upload

pytestmark = pytest.mark.django_db


# -- slug -------------------------------------------------------------------
def test_slug_generated_from_uzbek_title(make_book):
    book = make_book(title_uz="Oʻtkan kunlar", title_en="Bygone Days")
    assert book.slug == "otkan-kunlar"


def test_slug_is_unique(make_book):
    first = make_book(title_uz="Boburnoma")
    second = make_book(title_uz="Boburnoma")
    third = make_book(title_uz="Boburnoma")
    assert (first.slug, second.slug, third.slug) == ("boburnoma", "boburnoma-2", "boburnoma-3")


def test_explicit_slug_is_kept_and_editable(make_book):
    book = make_book(title_uz="Davlat", slug="the-republic")
    assert book.slug == "the-republic"
    book.slug = "republic"
    book.save()
    book.refresh_from_db()
    assert book.slug == "republic"


def test_slug_survives_title_change(make_book):
    book = make_book(title_uz="Birinchi nom")
    book.title_uz = "Ikkinchi nom"
    book.save()
    assert book.slug == "birinchi-nom"


def test_slug_falls_back_when_title_has_no_latin(make_book):
    assert make_book(title_uz="Ўтган кунлар").slug == "book"


# -- spine colour -----------------------------------------------------------
def test_spine_colour_extracted_from_cover(make_book):
    book = make_book(cover=image_upload(color=(31, 79, 216)))
    assert book.cover_color == "#1F4FD8"
    assert book.spine_bg == "#1F4FD8"
    assert book.spine_fg == images.WHITE


def test_light_cover_gets_dark_text(make_book):
    book = make_book(cover=image_upload(color=(240, 220, 120)))
    assert book.spine_fg == images.INK


def test_dominant_colour_prefers_artwork_over_white_margin(tmp_path):
    img = Image.new("RGB", (400, 600), (255, 255, 255))
    img.paste(Image.new("RGB", (240, 360), (160, 40, 40)), (80, 120))
    path = tmp_path / "c.png"
    img.save(path)
    with path.open("rb") as fp:
        r, g, b = images.hex_to_rgb(images.extract_dominant_color(fp))
    assert r > 120 and g < 80 and b < 80


def test_manual_spine_colours_override_auto(make_book):
    book = make_book(spine_color="#FFFFFF", cover=image_upload(color=(10, 10, 10)))
    assert book.spine_bg == "#FFFFFF"
    assert book.spine_fg == images.INK
    book.spine_text_color = "#FF0000"
    assert book.spine_fg == "#FF0000"


def test_invalid_hex_colour_rejected(make_book):
    book = make_book()
    book.spine_color = "blue"
    with pytest.raises(ValidationError) as exc:
        book.full_clean()
    assert "spine_color" in exc.value.message_dict


def test_contrast_ratio_matches_wcag():
    assert images.contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert images.contrast_ratio("#777777", "#777777") == pytest.approx(1.0)


# -- thumbnail --------------------------------------------------------------
def test_thumbnail_generated_as_webp_400px(make_book, settings):
    book = make_book(cover=image_upload(size=(1000, 1500)))
    assert book.cover_thumb.name.endswith(".webp")
    with Image.open(Path(settings.MEDIA_ROOT) / book.cover_thumb.name) as thumb:
        assert thumb.format == "WEBP"
        assert thumb.size == (400, 600)


def test_small_cover_is_not_upscaled(make_book, settings):
    book = make_book(cover=image_upload(size=(300, 450)))
    with Image.open(Path(settings.MEDIA_ROOT) / book.cover_thumb.name) as thumb:
        assert thumb.size == (300, 450)


def test_jpeg_and_webp_covers_accepted(make_book):
    assert make_book(cover=image_upload(fmt="JPEG")).cover_thumb
    assert make_book(cover=image_upload(fmt="WEBP")).cover_thumb


def test_uploaded_names_are_randomised(make_book):
    book = make_book(cover=image_upload(name="my secret scan.png"))
    assert "secret" not in book.cover.name
    assert book.cover.name.startswith("covers/") and book.cover.name.endswith(".png")


def test_changing_cover_regenerates_thumb_and_deletes_old_files(
    make_book, settings, django_capture_on_commit_callbacks
):
    book = make_book(cover=image_upload(color=(200, 0, 0)))
    old_cover, old_thumb = book.cover.name, book.cover_thumb.name
    media = Path(settings.MEDIA_ROOT)

    book = Book.objects.get(pk=book.pk)
    book.cover = image_upload(color=(0, 0, 200))
    with django_capture_on_commit_callbacks(execute=True):
        book.save()

    assert book.cover_thumb.name != old_thumb
    assert book.cover_color == "#0000C8"
    assert not (media / old_cover).exists()
    assert not (media / old_thumb).exists()
    assert (media / book.cover_thumb.name).exists()


def test_saving_without_cover_change_keeps_thumb(make_book):
    book = Book.objects.get(pk=make_book().pk)
    thumb = book.cover_thumb.name
    book.order = 5
    book.save()
    assert book.cover_thumb.name == thumb


def test_deleting_book_removes_files(make_book, settings, django_capture_on_commit_callbacks):
    book = make_book()
    media = Path(settings.MEDIA_ROOT)
    files = [media / book.cover.name, media / book.cover_thumb.name]
    with django_capture_on_commit_callbacks(execute=True):
        book.delete()
    assert not any(f.exists() for f in files)


# -- upload validation ------------------------------------------------------
def test_cover_validator_rejects_gif_disguised_as_jpg():
    fake = image_upload(fmt="GIF", name="cover.jpg")
    with pytest.raises(ValidationError) as exc:
        images.validate_cover(fake)
    assert exc.value.code == "invalid_format"


def test_cover_validator_rejects_non_image():
    with pytest.raises(ValidationError):
        images.validate_cover(SimpleUploadedFile("cover.png", b"not an image at all"))


def test_cover_validator_rejects_files_over_5mb():
    big = image_upload()
    big.size = images.MAX_COVER_BYTES + 1
    with pytest.raises(ValidationError) as exc:
        images.validate_cover(big)
    assert exc.value.code == "file_too_large"


# -- rating -----------------------------------------------------------------
@pytest.mark.parametrize("rating", [0, 6])
def test_rating_out_of_range_fails_validation(make_book, rating):
    book = make_book()
    book.rating = rating
    with pytest.raises(ValidationError) as exc:
        book.full_clean()
    assert "rating" in exc.value.message_dict


@pytest.mark.parametrize("rating", [None, 1, 5])
def test_rating_in_range_is_valid(make_book, rating):
    book = make_book(rating=rating)
    book.full_clean()


def test_rating_enforced_by_database(make_book):
    book = make_book()
    with pytest.raises(IntegrityError):
        Book.objects.filter(pk=book.pk).update(rating=9)


# -- shelf geometry ---------------------------------------------------------
@pytest.mark.parametrize(
    ("pages", "expected"),
    [(None, 38), (10, SPINE_MIN_WIDTH), (80, SPINE_MIN_WIDTH), (900, SPINE_MAX_WIDTH), (5000, SPINE_MAX_WIDTH)],
)
def test_spine_width_clamped(pages, expected):
    assert Book(pages=pages).spine_width == expected


def test_spine_width_grows_with_pages():
    assert Book(pages=200).spine_width < Book(pages=500).spine_width


@pytest.mark.parametrize(
    ("author", "initials"),
    [("Abdulla Qodiriy", "AQ"), ("Zahiriddin Muhammad Bobur", "ZB"), ("Plato", "PL"), ("J. R. R. Tolkien", "JT")],
)
def test_author_initials(author, initials):
    assert Book(author=author).author_initials == initials
