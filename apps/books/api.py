"""Public, read-only REST API."""

from __future__ import annotations

from django.conf import settings
from django.db.models import Count, Q
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_control
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError

from .models import Book, Genre
from .serializers import BookDetailSerializer, BookListSerializer, GenreSerializer

public_cache = method_decorator(cache_control(public=True, max_age=settings.API_CACHE_SECONDS), name="dispatch")


@public_cache
class BookViewSet(viewsets.ReadOnlyModelViewSet):
    """``GET /api/books/?genre=<slug>&status=<status>`` and ``GET /api/books/<slug>/``."""

    lookup_field = "slug"
    pagination_class = None

    def get_queryset(self):
        qs = Book.objects.published().select_related("genre").shelf_order()
        if self.action != "list":
            return qs
        params = self.request.query_params
        genre = params.get("genre")
        if genre:
            qs = qs.filter(genre__slug=genre)
        status = params.get("status")
        if status:
            if status not in Book.Status.values:
                raise ValidationError({"status": [f"Must be one of: {', '.join(Book.Status.values)}."]})
            qs = qs.filter(status=status)
        return qs

    def get_serializer_class(self):
        return BookListSerializer if self.action == "list" else BookDetailSerializer


@public_cache
class GenreViewSet(viewsets.ReadOnlyModelViewSet):
    """``GET /api/genres/``: only genres that contain at least one published book."""

    serializer_class = GenreSerializer
    pagination_class = None
    lookup_field = "slug"

    def get_queryset(self):
        return (
            Genre.objects.annotate(book_count=Count("books", filter=Q(books__is_published=True)))
            .filter(book_count__gt=0)
            .order_by("order", "slug")
        )
