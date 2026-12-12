"""django-modeltranslation registration: which fields exist in uz / ru / en."""

from modeltranslation.translator import TranslationOptions, register

from .models import Book, Genre


@register(Genre)
class GenreTranslationOptions(TranslationOptions):
    fields = ("name",)
    required_languages = ("uz",)


@register(Book)
class BookTranslationOptions(TranslationOptions):
    fields = ("title", "synopsis", "my_review", "favorite_quote")
    required_languages = {"uz": ("title", "synopsis"), "default": ()}
