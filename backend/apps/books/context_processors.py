"""Template context shared by every page: site name and language links."""

from __future__ import annotations

from django.conf import settings
from django.http import HttpRequest
from django.urls import translate_url
from django.utils.translation import get_language


def language_links(request: HttpRequest) -> list[dict[str, str | bool]]:
    """URLs of the current page in every language, query string preserved."""
    current = get_language()
    query = request.META.get("QUERY_STRING", "")
    path = request.path
    links = []
    for code, name in settings.LANGUAGES:
        url = translate_url(path, code)
        if query:
            url = f"{url}?{query}"
        links.append(
            {
                "code": code,
                "name": str(name),
                "label": code.upper(),
                "url": url,
                "absolute_url": request.build_absolute_uri(translate_url(path, code)),
                "active": code == current,
            }
        )
    return links


def site(request: HttpRequest) -> dict:
    return {
        "SITE_NAME": settings.SITE_NAME,
        "language_links": language_links(request),
    }
