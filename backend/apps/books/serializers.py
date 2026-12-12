"""API serializers.

Translated attributes (``title``, ``name``, ``synopsis`` ...) are read through
modeltranslation's descriptors, so they come back in the active language and
fall back to Uzbek when a translation is empty.
"""

from __future__ import annotations

from rest_framework import serializers

from .models import Book, Genre


def absolute_media_url(request, field) -> str | None:
    if not field:
        return None
    url = field.url
    return request.build_absolute_uri(url) if request is not None else url


class GenreSerializer(serializers.ModelSerializer):
    name = serializers.CharField()
    book_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Genre
        fields = ("slug", "name", "book_count")


class GenreRefSerializer(serializers.ModelSerializer):
    name = serializers.CharField()

    class Meta:
        model = Genre
        fields = ("slug", "name")


class SpineSerializer(serializers.Serializer):
    color = serializers.CharField(source="spine_bg")
    text_color = serializers.CharField(source="spine_fg")
    width = serializers.IntegerField(source="spine_width")


class BookListSerializer(serializers.ModelSerializer):
    """Everything the shelf needs to draw a book."""

    title = serializers.CharField()
    genre = GenreRefSerializer()
    status_label = serializers.CharField(source="get_status_display")
    initials = serializers.CharField(source="author_initials")
    cover = serializers.SerializerMethodField()
    cover_thumb = serializers.SerializerMethodField()
    spine = SpineSerializer(source="*")
    url = serializers.CharField(source="get_absolute_url")

    class Meta:
        model = Book
        fields = (
            "slug",
            "title",
            "author",
            "initials",
            "year_published",
            "pages",
            "genre",
            "status",
            "status_label",
            "rating",
            "cover",
            "cover_thumb",
            "spine",
            "url",
        )

    def get_cover(self, obj: Book) -> str | None:
        return absolute_media_url(self.context.get("request"), obj.cover)

    def get_cover_thumb(self, obj: Book) -> str | None:
        return absolute_media_url(self.context.get("request"), obj.cover_thumb or obj.cover)


class BookDetailSerializer(BookListSerializer):
    synopsis = serializers.CharField()
    my_review = serializers.CharField()
    favorite_quote = serializers.CharField()

    class Meta(BookListSerializer.Meta):
        fields = (
            *BookListSerializer.Meta.fields,
            "synopsis",
            "my_review",
            "favorite_quote",
            "external_url",
            "created_at",
            "updated_at",
        )
