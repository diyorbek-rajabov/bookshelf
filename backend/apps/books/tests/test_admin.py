from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.books.models import Book

from .factories import image_upload

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client(client):
    user = get_user_model().objects.create_superuser("diyorbek", "admin@example.com", "pass12345")
    client.force_login(user)
    return client


def test_admin_lives_at_configured_path(client, settings):
    assert reverse("admin:index") == f"/{settings.ADMIN_URL}"
    assert client.get("/admin/").status_code == 404


def test_admin_header(admin_client):
    assert "Bookshelf admin" in admin_client.get(reverse("admin:index")).content.decode()


def test_change_list_loads_with_thumbnails(admin_client, make_book):
    book = make_book(title_uz="Boburnoma")
    response = admin_client.get(reverse("admin:books_book_changelist"))
    html = response.content.decode()
    assert response.status_code == 200
    assert "Boburnoma" in html
    assert book.cover_thumb.url in html
    assert 'name="form-0-is_published"' in html  # editable inline


def test_change_list_filters_and_search(admin_client, make_book):
    make_book(title_uz="Boburnoma", status=Book.Status.READ)
    make_book(title_uz="Muqaddima", status=Book.Status.READING)
    url = reverse("admin:books_book_changelist")
    html = admin_client.get(url, {"status__exact": "reading"}).content.decode()
    assert "Muqaddima" in html and "Boburnoma" not in html
    html = admin_client.get(url, {"q": "bobur"}).content.decode()
    assert "Boburnoma" in html and "Muqaddima" not in html


def test_add_form_has_language_tabs_and_preview(admin_client):
    html = admin_client.get(reverse("admin:books_book_add")).content.decode()
    for field in ("title_uz", "title_ru", "title_en", "synopsis_uz", "my_review_en", "favorite_quote_ru"):
        assert f'name="{field}"' in html
    assert "bookshelf-preview" in html
    assert "admin/books/book_preview.js" in html


def test_add_book_with_cover(admin_client, genre):
    data = {
        "title_uz": "Oʻtkan kunlar",
        "title_ru": "Минувшие дни",
        "title_en": "Bygone Days",
        "slug": "",
        "author": "Abdulla Qodiriy",
        "genre": genre.pk,
        "year_published": "1926",
        "pages": "432",
        "status": "read",
        "rating": "5",
        "synopsis_uz": "Roman.",
        "synopsis_ru": "Роман.",
        "synopsis_en": "A novel.",
        "my_review_uz": "",
        "my_review_ru": "",
        "my_review_en": "",
        "favorite_quote_uz": "",
        "favorite_quote_ru": "",
        "favorite_quote_en": "",
        "cover": image_upload(color=(122, 46, 46), fmt="JPEG"),
        "spine_color": "",
        "spine_text_color": "",
        "is_published": "on",
        "order": "0",
        "external_url": "example.com/book",
    }
    response = admin_client.post(reverse("admin:books_book_add"), data)
    assert response.status_code == 302, response.content.decode()[:2000]
    book = Book.objects.get()
    assert book.slug == "otkan-kunlar"
    assert book.cover_thumb.name.endswith(".webp")
    assert book.cover_color.startswith("#")
    assert book.external_url == "https://example.com/book"

    # ... and it is immediately on the public shelf
    from rest_framework.test import APIClient

    slugs = [b["slug"] for b in APIClient().get("/uz/api/books/?genre=fiction").json()]
    assert slugs == ["otkan-kunlar"]


def test_add_book_rejects_fake_image(admin_client, genre):
    from django.core.files.uploadedfile import SimpleUploadedFile

    data = {
        "title_uz": "Soxta",
        "author": "X",
        "genre": genre.pk,
        "status": "read",
        "synopsis_uz": "x",
        "cover": SimpleUploadedFile("cover.jpg", b"GIF89a not really", content_type="image/jpeg"),
        "order": "0",
    }
    response = admin_client.post(reverse("admin:books_book_add"), data)
    assert response.status_code == 200
    assert not Book.objects.exists()


def test_rating_out_of_range_rejected_in_admin(admin_client, genre):
    data = {
        "title_uz": "Kitob",
        "author": "X",
        "genre": genre.pk,
        "status": "read",
        "rating": "6",
        "synopsis_uz": "x",
        "cover": image_upload(),
        "order": "0",
    }
    response = admin_client.post(reverse("admin:books_book_add"), data)
    assert response.status_code == 200
    assert not Book.objects.exists()


def test_genre_admin(admin_client, genre):
    assert admin_client.get(reverse("admin:books_genre_changelist")).status_code == 200


def test_seed_command_is_idempotent(db, settings):
    from django.core.management import call_command

    from apps.books.management.commands.seed_books import BOOKS, GENRES

    call_command("seed_books")
    call_command("seed_books")
    assert Book.objects.count() == len(BOOKS) == 26
    assert Book.objects.filter(cover_thumb="").count() == 0
    assert set(Book.objects.values_list("cover_source", flat=True)) == {"placeholder"}
    assert Book.objects.values("genre").distinct().count() == len(GENRES)
    for book in Book.objects.all():
        assert book.title_uz and book.title_ru and book.title_en
        assert book.synopsis_uz and book.synopsis_ru and book.synopsis_en
