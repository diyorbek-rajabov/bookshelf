from __future__ import annotations

import pytest
from django.urls import reverse

from apps.books.models import Book

pytestmark = pytest.mark.django_db


def slugs(response) -> list[str]:
    return [item["slug"] for item in response.json()]


def test_list_returns_published_books_in_shelf_order(api_client, make_book):
    a = make_book(order=2)
    b = make_book(order=1)
    c = make_book(order=2)  # same order: newer first
    response = api_client.get("/uz/api/books/")
    assert response.status_code == 200
    assert slugs(response) == [b.slug, c.slug, a.slug]


def test_list_is_not_paginated(api_client, make_book):
    for _ in range(3):
        make_book()
    assert isinstance(api_client.get("/api/books/").json(), list)


def test_list_item_shape(api_client, make_book):
    book = make_book(title_uz="Boburnoma", rating=5, pages=560, year_published=1530)
    item = api_client.get("/uz/api/books/").json()[0]
    assert item["slug"] == book.slug
    assert item["title"] == "Boburnoma"
    assert item["genre"] == {"slug": "fiction", "name": "Badiiy adabiyot"}
    assert item["spine"] == {"color": book.spine_bg, "text_color": book.spine_fg, "width": book.spine_width}
    assert item["initials"] == "AQ"
    assert item["url"] == f"/uz/books/{book.slug}/"
    assert item["status"] == "read"


def test_images_are_absolute_urls(api_client, make_book):
    make_book()
    item = api_client.get("/uz/api/books/").json()[0]
    assert item["cover"].startswith("http://testserver/media/covers/")
    assert item["cover_thumb"].startswith("http://testserver/media/covers/thumbs/")
    assert item["cover_thumb"].endswith(".webp")


def test_filter_by_genre(api_client, make_book, other_genre):
    fiction = make_book()
    history = make_book(genre=other_genre)
    assert slugs(api_client.get("/uz/api/books/?genre=fiction")) == [fiction.slug]
    assert slugs(api_client.get("/uz/api/books/?genre=history")) == [history.slug]
    assert slugs(api_client.get("/uz/api/books/?genre=unknown")) == []


def test_filter_by_status(api_client, make_book):
    reading = make_book(status=Book.Status.READING)
    make_book(status=Book.Status.READ)
    assert slugs(api_client.get("/uz/api/books/?status=reading")) == [reading.slug]


def test_invalid_status_filter_is_400(api_client):
    response = api_client.get("/uz/api/books/?status=burnt")
    assert response.status_code == 400
    assert "status" in response.json()


def test_detail(api_client, make_book):
    book = make_book(my_review_uz="Ajoyib.", favorite_quote_uz="Iqtibos.", external_url="https://example.com/b")
    data = api_client.get(f"/uz/api/books/{book.slug}/").json()
    assert data["synopsis"] == "Qisqacha mazmun."
    assert data["my_review"] == "Ajoyib."
    assert data["favorite_quote"] == "Iqtibos."
    assert data["external_url"] == "https://example.com/b"


def test_unpublished_hidden_from_list_and_detail(api_client, make_book):
    visible = make_book()
    hidden = make_book(is_published=False)
    assert slugs(api_client.get("/uz/api/books/")) == [visible.slug]
    assert api_client.get(f"/uz/api/books/{hidden.slug}/").status_code == 404


def test_genres_only_with_published_books(api_client, make_book, genre, other_genre):
    make_book(genre=genre)
    make_book(genre=other_genre, is_published=False)
    data = api_client.get("/uz/api/genres/").json()
    assert data == [{"slug": "fiction", "name": "Badiiy adabiyot", "book_count": 1}]


@pytest.mark.parametrize(
    ("prefix", "title", "genre_name", "status_label"),
    [
        ("uz", "Kitob uz", "Badiiy adabiyot", "Oʻqilgan"),
        ("ru", "Книга ru", "Художественная", "Прочитано"),
        ("en", "Book en", "Fiction", "Read"),
    ],
)
def test_language_from_url_prefix(api_client, make_book, prefix, title, genre_name, status_label):
    book = make_book(title_uz="Kitob uz", title_ru="Книга ru", title_en="Book en")
    item = api_client.get(f"/{prefix}/api/books/").json()[0]
    assert item["title"] == title
    assert item["genre"]["name"] == genre_name
    assert item["status_label"] == status_label
    assert item["url"] == f"/{prefix}/books/{book.slug}/"


def test_language_from_accept_language_header(api_client, make_book):
    make_book(title_uz="Kitob uz", title_ru="Книга ru", title_en="Book en")
    response = api_client.get("/api/books/", HTTP_ACCEPT_LANGUAGE="ru-RU,ru;q=0.9")
    assert response.json()[0]["title"] == "Книга ru"
    assert "Accept-Language" in response["Vary"]


def test_empty_translation_falls_back_to_uzbek(api_client, make_book):
    book = make_book(
        title_uz="Mulohazalar", title_ru="", title_en="",
        synopsis_uz="Stoik qaydlar.", synopsis_ru="", synopsis_en="",
        my_review_uz="Sevimli kitobim.", my_review_en="",
    )  # fmt: skip
    for lang in ("ru", "en"):
        data = api_client.get(f"/{lang}/api/books/{book.slug}/").json()
        assert data["title"] == "Mulohazalar"
        assert data["synopsis"] == "Stoik qaydlar."
        assert data["my_review"] == "Sevimli kitobim."


def test_cache_headers(api_client, make_book):
    make_book()
    response = api_client.get(reverse("api-i18n:book-list"))
    assert "public" in response["Cache-Control"]
    assert "max-age=60" in response["Cache-Control"]
    assert response.has_header("ETag")


def test_api_is_read_only(api_client):
    assert api_client.post("/uz/api/books/", {"title": "x"}, format="json").status_code == 405
