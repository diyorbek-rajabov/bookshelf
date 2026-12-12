from __future__ import annotations

import json
import re

import pytest
from django.core.management import call_command

pytestmark = pytest.mark.django_db

LANGS = ["uz", "ru", "en"]


@pytest.mark.parametrize(
    ("lang", "heading"),
    [("uz", "Men oʻqigan kitoblar"), ("ru", "Книги, которые я прочитал"), ("en", "Books I have read")],
)
def test_home_renders_in_every_language(client, make_book, lang, heading):
    book = make_book(title_uz="Boburnoma", title_ru="Бабур-наме", title_en="The Baburnama")
    response = client.get(f"/{lang}/")
    html = response.content.decode()
    assert response.status_code == 200
    assert f'<html lang="{lang}">' in html
    assert heading in html
    assert f'data-api-books="/{lang}/api/books/"' in html
    # server-rendered fallback list for crawlers / no-JS
    assert f'href="/{lang}/books/{book.slug}/"' in html
    strings = json.loads(re.search(r'<script id="shelf-strings" type="application/json">(.*?)</script>', html).group(1))
    assert {"all", "announce", "openBook", "empty", "error", "loading"} <= strings.keys()


def test_root_redirects_to_language_prefix(client):
    response = client.get("/", HTTP_ACCEPT_LANGUAGE="uz")
    assert response.status_code == 302
    assert response["Location"] == "/uz/"


def test_root_honours_accept_language(client):
    assert client.get("/", HTTP_ACCEPT_LANGUAGE="ru")["Location"] == "/ru/"


def test_home_passes_valid_initial_genre_and_book(client, make_book):
    book = make_book()
    html = client.get(f"/uz/?genre=fiction&book={book.slug}").content.decode()
    assert 'data-initial-genre="fiction"' in html
    assert f'data-initial-book="{book.slug}"' in html
    assert 'data-initial-genre=""' in client.get("/uz/?genre=nope").content.decode()


@pytest.mark.parametrize(
    ("lang", "title", "status", "back"),
    [
        ("uz", "Mulohazalar", "Oʻqilgan", "Javonga qaytish"),
        ("ru", "Наедине с собой", "Прочитано", "Вернуться к полке"),
        ("en", "Meditations", "Read", "Back to shelf"),
    ],
)
def test_detail_renders_in_every_language(client, make_book, lang, title, status, back):
    book = make_book(
        title_uz="Mulohazalar",
        title_ru="Наедине с собой",
        title_en="Meditations",
        rating=4,
        pages=254,
        my_review_uz="Sevimli.",
        my_review_ru="Любимая.",
        my_review_en="Favourite.",
        favorite_quote_en="Quote.",
        external_url="https://example.com/meditations",
    )
    response = client.get(f"/{lang}/books/{book.slug}/")
    html = response.content.decode()
    assert response.status_code == 200
    assert f'<html lang="{lang}">' in html
    assert f"<title>{title} — Abdulla Qodiriy · Diyorbek&#x27;s Bookshelf</title>" in html
    assert f'<h1 class="detail__title">{title}</h1>' in html
    assert status in html and back in html
    assert 'href="https://example.com/meditations"' in html and 'rel="noopener noreferrer"' in html


def test_detail_seo_tags(client, make_book):
    book = make_book(title_en="Meditations", synopsis_en="Stoic notes. " * 30, year_published=180)
    html = client.get(f"/en/books/{book.slug}/").content.decode()
    description = re.search(r'<meta name="description" content="([^"]*)">', html).group(1)
    assert description.startswith("Stoic notes.") and len(description) <= 160
    assert re.search(r'<meta property="og:image" content="http://testserver/media/covers/[^"]+">', html)
    assert '<meta property="og:type" content="book">' in html
    assert '<meta property="og:title" content="Meditations — Abdulla Qodiriy">' in html
    for lang in LANGS:
        assert f'<link rel="alternate" hreflang="{lang}" href="http://testserver/{lang}/books/{book.slug}/">' in html
    assert f'hreflang="x-default" href="http://testserver/uz/books/{book.slug}/"' in html
    assert f'<link rel="canonical" href="http://testserver/en/books/{book.slug}/">' in html
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))
    assert ld["@type"] == "Book" and ld["name"] == "Meditations" and ld["datePublished"] == "180"


def test_detail_json_ld_cannot_break_out_of_script(client, make_book):
    book = make_book(title_en="</script><script>alert(1)</script>")
    html = client.get(f"/en/books/{book.slug}/").content.decode()
    assert "</script><script>alert(1)" not in html


def test_detail_back_link_keeps_book_and_tab(client, make_book):
    book = make_book()
    html = client.get(f"/uz/books/{book.slug}/?tab=fiction").content.decode()
    assert f'href="/uz/?genre=fiction&amp;book={book.slug}"' in html
    html = client.get(f"/uz/books/{book.slug}/?tab=bogus").content.decode()
    assert f'href="/uz/?book={book.slug}"' in html


def test_detail_falls_back_to_uzbek_content(client, make_book):
    book = make_book(title_uz="Muqaddima", title_en="", synopsis_uz="Tarix falsafasi.", synopsis_en="")
    html = client.get(f"/en/books/{book.slug}/").content.decode()
    assert '<h1 class="detail__title">Muqaddima</h1>' in html
    assert "Tarix falsafasi." in html


@pytest.mark.parametrize("lang", LANGS)
def test_unpublished_book_is_404(client, make_book, lang):
    book = make_book(is_published=False)
    response = client.get(f"/{lang}/books/{book.slug}/")
    assert response.status_code == 404


def test_unknown_book_is_404(client, db):
    assert client.get("/uz/books/does-not-exist/").status_code == 404


def test_language_switcher_keeps_page_and_query(client, make_book):
    book = make_book()
    html = client.get(f"/ru/books/{book.slug}/?tab=fiction").content.decode()
    assert f'href="/en/books/{book.slug}/?tab=fiction" hreflang="en"' in html
    assert f'href="/uz/books/{book.slug}/?tab=fiction" hreflang="uz"' in html
    assert 'aria-current="true">RU</a>' in html


@pytest.mark.parametrize("lang", LANGS)
def test_about_page(client, make_book, lang):
    make_book()
    response = client.get(f"/{lang}/about/")
    assert response.status_code == 200
    assert f'<html lang="{lang}">' in response.content.decode()


def test_robots_and_sitemap(client, make_book, settings):
    book = make_book()
    robots = client.get("/robots.txt").content.decode()
    assert f"Disallow: /{settings.ADMIN_URL}" in robots and "Sitemap: http://testserver/sitemap.xml" in robots
    sitemap = client.get("/sitemap.xml").content.decode()
    for lang in LANGS:
        assert f"http://testserver/{lang}/books/{book.slug}/" in sitemap
    hidden = make_book(is_published=False)
    assert hidden.slug not in client.get("/sitemap.xml").content.decode()


def test_all_ui_strings_are_translated():
    call_command("translations", "check")
