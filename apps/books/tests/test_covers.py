"""Open Library covers: ranking, download checks, fetch_covers command, admin action.

No network: ``openlibrary._get`` is replaced with a fake.
"""

from __future__ import annotations

import io
import json

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from PIL import Image

from apps.books.models import Book
from apps.books.services import openlibrary

from .factories import image_upload

pytestmark = pytest.mark.django_db


def jpeg_bytes(color=(20, 120, 60)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (500, 750), color).save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture
def fake_openlibrary(monkeypatch):
    calls: list[str] = []
    search_docs = [
        {"title": "The Republic of Plato, Books I-V", "author_name": ["Plato"], "cover_i": 1, "edition_count": 900},
        {"title": "The Republic", "author_name": ["Someone Else"], "cover_i": 2, "edition_count": 50},
        {"title": "The Republic", "author_name": ["Plato"], "cover_i": 3, "edition_count": 10},
        {"title": "The Republic", "author_name": ["Plato"], "edition_count": 5000},  # no cover
    ]

    def fake_get(url: str, limit: int) -> bytes:
        calls.append(url)
        if url.startswith(openlibrary.SEARCH_URL):
            return json.dumps({"docs": search_docs}).encode()
        if "/b/id/404-" in url:
            raise openlibrary.OpenLibraryError("HTTP Error 404")
        if "/b/id/666-" in url:
            return b"<html>not an image</html>"
        return jpeg_bytes()

    monkeypatch.setattr(openlibrary, "_get", fake_get)
    monkeypatch.setattr("apps.books.management.commands.fetch_covers.PAUSE_SECONDS", 0)
    return calls


def test_rank_prefers_exact_title_then_author_then_editions():
    docs = [
        {"title": "Republic (abridged)", "author_name": ["Plato"], "cover_i": 1, "edition_count": 999},
        {"title": "The Republic", "author_name": ["Other"], "cover_i": 2, "edition_count": 100},
        {"title": "The Republic", "author_name": ["Plato"], "cover_i": 3, "edition_count": 10},
        {"title": "The Republic", "author_name": ["Plato"], "edition_count": 10_000},
    ]
    assert [d["cover_i"] for d in openlibrary.rank_docs(docs, "The Republic", "Plato")] == [3, 2, 1]


def test_find_cover_id(fake_openlibrary):
    assert openlibrary.find_cover_id("The Republic", "Plato") == 3
    assert "author=Plato" in fake_openlibrary[0]


def test_refuses_other_hosts():
    with pytest.raises(openlibrary.OpenLibraryError):
        openlibrary._get("https://example.com/cover.jpg", limit=10)


def test_download_rejects_non_images(fake_openlibrary):
    with pytest.raises(openlibrary.OpenLibraryError):
        openlibrary.download_cover(666)


def test_admin_upload_has_no_source_and_seed_marks_placeholder(make_book):
    book = make_book()
    assert book.cover_source == ""
    book._cover_source = "placeholder"
    book.cover = image_upload(color=(1, 2, 3))
    book.save()
    assert book.cover_source == "placeholder"
    book.cover = image_upload(color=(4, 5, 6))  # e.g. a later admin upload
    book.save()
    assert book.cover_source == ""


def test_fetch_covers_replaces_placeholders_only(fake_openlibrary, settings):
    call_command("seed_books")
    uploaded = Book.objects.get(slug="davlat")
    uploaded.cover = image_upload(color=(200, 200, 0))
    uploaded.save()  # now an "admin upload"
    old_thumb = Book.objects.get(slug="jinoyat-va-jazo").cover_thumb.name

    call_command("fetch_covers")

    crime = Book.objects.get(slug="jinoyat-va-jazo")
    assert crime.cover_source == "openlibrary:15183762"
    assert crime.cover_thumb.name != old_thumb
    assert crime.cover_color == "#14783C"  # extracted from the new (green) cover
    assert Book.objects.get(slug="davlat").cover_source == ""  # upload kept
    assert Book.objects.get(slug="otkan-kunlar").cover_source == "placeholder"  # no id pinned

    # running again downloads nothing new
    fake_openlibrary.clear()
    call_command("fetch_covers")
    assert not [u for u in fake_openlibrary if "/b/id/" in u]


def test_fetch_covers_search_for_unpinned_book(fake_openlibrary):
    call_command("seed_books")
    call_command("fetch_covers", "otkan-kunlar", "--search")
    # no exact title in the (fake) results: the most published edition wins
    assert Book.objects.get(slug="otkan-kunlar").cover_source == "openlibrary:1"


def test_fetch_covers_keeps_placeholder_when_download_fails(fake_openlibrary, make_book, monkeypatch, capsys):
    book = make_book()
    book._cover_source = "placeholder"
    book.cover = image_upload()
    book.save()
    monkeypatch.setattr(openlibrary, "cover_id_for", lambda b: 404)
    call_command("fetch_covers", book.slug, "--search")
    assert Book.objects.get(pk=book.pk).cover_source == "placeholder"
    assert "404" in capsys.readouterr().err


def test_admin_action_finds_cover(fake_openlibrary, client, make_book):
    user = get_user_model().objects.create_superuser("diyorbek", "a@example.com", "pass12345")
    client.force_login(user)
    book = make_book(title_en="The Republic", author="Plato")
    response = client.post(
        reverse("admin:books_book_changelist"),
        {"action": "fetch_open_library_cover", "_selected_action": [book.pk]},
        follow=True,
    )
    assert response.status_code == 200
    assert Book.objects.get(pk=book.pk).cover_source == "openlibrary:3"
