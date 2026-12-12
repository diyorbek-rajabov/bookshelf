"""Server-rendered pages: home (shelf), book detail, about, robots.txt."""

from __future__ import annotations

import json

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.safestring import mark_safe
from django.utils.text import Truncator
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from .models import Book, Genre


def _valid_genre(slug: str | None) -> str:
    if slug and Genre.objects.filter(slug=slug, books__is_published=True).exists():
        return slug
    return ""


@require_GET
def home(request: HttpRequest) -> HttpResponse:
    # A plain list for crawlers / no-JS visitors; the shelf itself loads via the API.
    books = Book.objects.published().select_related("genre").shelf_order()
    context = {
        "books": books,
        "initial_genre": _valid_genre(request.GET.get("genre")),
        "initial_book": request.GET.get("book", "")[:220],
        "api_books_url": reverse("api-i18n:book-list"),
        "api_genres_url": reverse("api-i18n:genre-list"),
        "shelf_strings": {
            "all": _("All"),
            "announce": _("Book %(index)s of %(total)s: %(title)s by %(author)s"),
            "openBook": _("Open the page of “%(title)s” by %(author)s"),
            "empty": _("No books in this genre yet."),
            "error": _("Could not load the books. Check your connection and try again."),
            "loading": _("Loading books…"),
        },
    }
    return render(request, "books/home.html", context)


@require_GET
def book_detail(request: HttpRequest, slug: str) -> HttpResponse:
    book = get_object_or_404(Book.objects.published().select_related("genre"), slug=slug)
    tab = _valid_genre(request.GET.get("tab"))
    back_params = {"book": book.slug}
    if tab:
        back_params = {"genre": tab, **back_params}
    image = book.cover_thumb or book.cover
    width, height = _cover_size(book)
    og_image = request.build_absolute_uri(book.cover.url) if book.cover else ""
    description = Truncator(book.synopsis.replace("\n", " ")).chars(160)
    context = {
        "book": book,
        "back_url": f"{reverse('books:home')}?{urlencode(back_params)}",
        "meta_description": description,
        "og_image": og_image,
        "cover_url": book.cover.url if book.cover else "",
        "cover_width": width,
        "cover_height": height,
        "thumb_url": image.url if image else "",
        "rating_range": range(1, 6),
        "json_ld": _json_ld(book, request.build_absolute_uri(), og_image, description),
    }
    return render(request, "books/detail.html", context)


def _cover_size(book: Book) -> tuple[int, int]:
    try:
        return book.cover.width, book.cover.height
    except (OSError, ValueError):  # file missing in storage
        return 400, 600


def _json_ld(book: Book, url: str, image: str, description: str) -> str:
    data: dict = {
        "@context": "https://schema.org",
        "@type": "Book",
        "name": book.title,
        "author": {"@type": "Person", "name": book.author},
        "url": url,
        "description": description,
        "genre": book.genre.name,
    }
    if image:
        data["image"] = image
    if book.year_published:
        data["datePublished"] = str(book.year_published)
    if book.pages:
        data["numberOfPages"] = book.pages
    if book.rating:
        data["review"] = {
            "@type": "Review",
            "reviewRating": {"@type": "Rating", "ratingValue": book.rating, "bestRating": 5},
            "author": {"@type": "Person", "name": "Diyorbek"},
        }
    # Escape characters that could close the <script> element.
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
    payload = payload.replace("&", "\\u0026")
    return mark_safe(payload)  # escaped above


@require_GET
def about(request: HttpRequest) -> HttpResponse:
    stats = {
        "read": Book.objects.published().filter(status=Book.Status.READ).count(),
        "reading": Book.objects.published().filter(status=Book.Status.READING).count(),
    }
    return render(request, "books/about.html", {"stats": stats})


@require_GET
def robots_txt(request: HttpRequest) -> HttpResponse:
    lines = [
        "User-agent: *",
        f"Disallow: /{settings.ADMIN_URL}",
        "Disallow: /api/",
        f"Sitemap: {request.build_absolute_uri(reverse('sitemap'))}",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")
