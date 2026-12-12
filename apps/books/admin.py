"""Admin for the single site owner: tabbed uz / ru / en translations."""

from django import forms
from django.contrib import admin, messages
from django.db import models
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TabbedTranslationAdmin

from .models import Book, Genre
from .services import openlibrary

admin.site.site_header = "Bookshelf admin"
admin.site.site_title = "Bookshelf admin"
admin.site.index_title = _("Library")


class ColorTextInput(forms.TextInput):
    """A hex text field; admin JS adds a colour picker next to it."""

    def __init__(self, attrs=None):
        base = {
            "class": "js-hex-color",
            "placeholder": "auto",
            "maxlength": "7",
            "size": "9",
            "autocomplete": "off",
            "spellcheck": "false",
        }
        super().__init__({**base, **(attrs or {})})


class BookAdminForm(forms.ModelForm):
    external_url = forms.URLField(
        label=_("external link"),
        required=False,
        assume_scheme="https",
        help_text=_("Where to buy or read it."),
    )

    class Meta:
        model = Book
        fields = (
            "title",
            "slug",
            "author",
            "genre",
            "year_published",
            "pages",
            "status",
            "rating",
            "synopsis",
            "my_review",
            "favorite_quote",
            "cover",
            "spine_color",
            "spine_text_color",
            "external_url",
            "order",
            "is_published",
        )
        widgets = {
            "spine_color": ColorTextInput(),
            "spine_text_color": ColorTextInput(),
        }

    def clean_spine_color(self) -> str:
        return (self.cleaned_data.get("spine_color") or "").upper()

    def clean_spine_text_color(self) -> str:
        return (self.cleaned_data.get("spine_text_color") or "").upper()


@admin.register(Genre)
class GenreAdmin(TabbedTranslationAdmin):
    list_display = ("name", "slug", "order", "book_count")
    list_editable = ("order",)
    search_fields = ("name_uz", "name_ru", "name_en", "slug")
    prepopulated_fields = {"slug": ("name_uz",)}
    ordering = ("order", "slug")

    @admin.display(description=_("books"))
    def book_count(self, obj: Genre) -> int:
        return obj.books.count()


@admin.register(Book)
class BookAdmin(TabbedTranslationAdmin):
    form = BookAdminForm
    list_display = (
        "thumb",
        "title",
        "author",
        "genre",
        "status",
        "rating",
        "is_published",
        "order",
    )
    list_display_links = ("thumb", "title")
    list_editable = ("is_published", "order")
    list_filter = ("genre", "status", "is_published")
    search_fields = ("title_uz", "title_ru", "title_en", "author")
    list_select_related = ("genre",)
    list_per_page = 50
    ordering = ("order", "-created_at")
    readonly_fields = ("cover_preview", "cover_color", "cover_source", "created_at", "updated_at")
    actions = ("fetch_open_library_cover",)
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}
    save_on_top = True

    fieldsets = (
        (
            _("Main info"),
            {"fields": ("title", "slug", "author", "genre", "year_published", "pages", "status", "rating")},
        ),
        (_("Translations"), {"fields": ("synopsis", "favorite_quote")}),
        (
            _("Cover & spine"),
            {"fields": ("cover", "cover_preview", "spine_color", "spine_text_color", "cover_color", "cover_source")},
        ),
        (_("My review"), {"fields": ("my_review",)}),
        (_("Publishing"), {"fields": ("is_published", "order", "external_url", "created_at", "updated_at")}),
    )

    class Media:
        css = {"all": ("admin/books/book_admin.css",)}
        js = ("admin/books/book_preview.js",)

    @admin.action(description=_("Find cover on Open Library"))
    def fetch_open_library_cover(self, request, queryset) -> None:
        found, missing = [], []
        for book in queryset:
            try:
                openlibrary.attach_cover(book, openlibrary.cover_id_for(book))
            except openlibrary.OpenLibraryError:
                missing.append(str(book))
            else:
                found.append(str(book))
        if found:
            self.message_user(request, _("New cover: %(books)s") % {"books": ", ".join(found)}, messages.SUCCESS)
        if missing:
            self.message_user(request, _("No cover found: %(books)s") % {"books": ", ".join(missing)}, messages.WARNING)

    @admin.display(description=_("cover"))
    def thumb(self, obj: Book) -> str:
        image = obj.cover_thumb or obj.cover
        if not image:
            return "—"
        return format_html(
            '<img src="{}" alt="" class="bookshelf-list-thumb" width="36" height="54" decoding="async">',
            image.url,
        )

    @admin.display(description=_("preview"))
    def cover_preview(self, obj: Book | None) -> str:
        """Container filled live by book_preview.js; server state is the initial value."""
        image_url = ""
        if obj and obj.pk:
            image = obj.cover_thumb or obj.cover
            image_url = image.url if image else ""
        title = obj.title if obj and obj.pk else ""
        initials = obj.author_initials if obj and obj.pk else ""
        width = obj.spine_width if obj and obj.pk else 38
        cover_color = obj.cover_color if obj and obj.pk else ""
        return format_html(
            '<div class="bookshelf-preview" data-cover-color="{}" data-spine-width="{}">'
            '<div class="bookshelf-preview__spine" aria-hidden="true">'
            '<span class="bookshelf-preview__title">{}</span>'
            '<span class="bookshelf-preview__initials">{}</span></div>'
            '<div class="bookshelf-preview__cover">'
            '<img src="{}" alt="" {}><span class="bookshelf-preview__empty"{}>{}</span></div>'
            '<p class="bookshelf-preview__meta"><span class="bookshelf-preview__swatch"></span>'
            '<span class="bookshelf-preview__label"></span></p>'
            "</div>",
            cover_color,
            width,
            title,
            initials,
            image_url,
            "" if image_url else "hidden",
            " hidden" if image_url else "",
            _("Choose a cover to see the preview."),
        )
