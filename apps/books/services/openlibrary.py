"""Book covers from Open Library (https://openlibrary.org/dev/docs/api/covers).

Open Library's Covers API is meant for showing covers on sites like this
one. Requests go to two fixed https hosts only; downloads are capped at the
cover size limit and checked like any upload.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile

from . import images

SEARCH_URL = "https://openlibrary.org/search.json"
COVER_URL = "https://covers.openlibrary.org/b/id/{cover_id}-L.jpg?default=false"
USER_AGENT = "BookshelfCovers/1.0 (personal bookshelf site)"
TIMEOUT = 20


class OpenLibraryError(Exception):
    """Network failure, no match, or a file that is not a usable cover."""


def _get(url: str, limit: int) -> bytes:
    if not url.startswith(("https://openlibrary.org/", "https://covers.openlibrary.org/")):
        raise OpenLibraryError(f"Refusing to fetch {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 - host checked above
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310 - fixed https hosts
            data = response.read(limit + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise OpenLibraryError(str(exc)) from exc
    if len(data) > limit:
        raise OpenLibraryError("Response is too large.")
    return data


def _norm(text: str) -> str:
    return re.sub(r"[^0-9a-z]", "", text.lower())


def rank_docs(docs: list[dict], title: str, author: str = "") -> list[dict]:
    """Search results with a cover, best first: exact title, author match, most editions."""
    wanted_title, wanted_author = _norm(title), _norm(author.split()[-1]) if author.split() else ""

    def key(doc: dict) -> tuple:
        authors = _norm(" ".join(doc.get("author_name") or []))
        return (
            _norm(doc.get("title", "")) != wanted_title,
            bool(wanted_author) and wanted_author not in authors,
            -(doc.get("edition_count") or 0),
        )

    return sorted((d for d in docs if d.get("cover_i")), key=key)


def find_cover_id(title: str, author: str = "") -> int:
    params = {"title": title, "limit": 20, "fields": "title,author_name,cover_i,edition_count"}
    if author:
        params["author"] = author
    data = _get(f"{SEARCH_URL}?{urllib.parse.urlencode(params)}", limit=2 * 1024 * 1024)
    try:
        docs = json.loads(data).get("docs", [])
    except ValueError as exc:
        raise OpenLibraryError("Unexpected search response.") from exc
    ranked = rank_docs(docs, title, author)
    if not ranked:
        raise OpenLibraryError(f"No cover found for “{title}”.")
    return int(ranked[0]["cover_i"])


def download_cover(cover_id: int) -> ContentFile:
    data = _get(COVER_URL.format(cover_id=int(cover_id)), limit=images.MAX_COVER_BYTES)
    content = ContentFile(data, name=f"openlibrary-{int(cover_id)}.jpg")
    try:
        images.validate_cover(content)
    except ValidationError as exc:
        raise OpenLibraryError(f"Cover {cover_id} is not a valid image.") from exc
    content.seek(0)
    return content


def source_for(cover_id: int) -> str:
    return f"openlibrary:{int(cover_id)}"


def attach_cover(book, cover_id: int) -> None:
    """Download cover ``cover_id`` and save it on ``book`` (thumbnail + colours follow)."""
    content = download_cover(cover_id)
    book.cover = content
    book._cover_source = source_for(cover_id)
    book.save()


def cover_id_for(book) -> int:
    """Search Open Library by the book's English (else Uzbek) title and author."""
    return find_cover_id(book.title_en or book.title_uz, book.author)
