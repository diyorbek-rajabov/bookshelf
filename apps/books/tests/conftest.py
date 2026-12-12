from __future__ import annotations

import itertools

import pytest
from rest_framework.test import APIClient

from apps.books.models import Book, Genre

from .factories import image_upload

_counter = itertools.count(1)


@pytest.fixture(autouse=True)
def _media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def genre(db) -> Genre:
    return Genre.objects.create(name_uz="Badiiy adabiyot", name_ru="Художественная", name_en="Fiction", slug="fiction")


@pytest.fixture
def other_genre(db) -> Genre:
    return Genre.objects.create(name_uz="Tarix", name_ru="История", name_en="History", slug="history", order=5)


@pytest.fixture
def make_book(db, genre):
    def factory(**overrides) -> Book:
        n = next(_counter)
        data = {
            "title_uz": f"Kitob {n}",
            "title_ru": f"Книга {n}",
            "title_en": f"Book {n}",
            "synopsis_uz": "Qisqacha mazmun.",
            "synopsis_ru": "Краткое содержание.",
            "synopsis_en": "Short synopsis.",
            "author": "Abdulla Qodiriy",
            "genre": genre,
            "pages": 300,
            "cover": image_upload(),
        }
        data.update(overrides)
        return Book.objects.create(**data)

    return factory


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()
