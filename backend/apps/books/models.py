"""Bookshelf data model.

Translated fields (``Genre.name``, ``Book.title``, ``synopsis``, ``my_review``,
``favorite_quote``) are registered in ``translation.py``; django-modeltranslation
adds ``<field>_uz``, ``<field>_ru`` and ``<field>_en`` columns and makes the
plain attribute return the active language, falling back to Uzbek.
"""

from __future__ import annotations

import contextlib
import posixpath

from django.core.validators import (
    FileExtensionValidator,
    MaxValueValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import models, transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from .services import images

hex_color_validator = RegexValidator(
    regex=r"^#[0-9A-Fa-f]{6}$",
    message=_("Enter a colour like #1F4FD8."),
)

SPINE_MIN_WIDTH = 28
SPINE_MAX_WIDTH = 56
SPINE_DEFAULT_WIDTH = 38
# Page counts mapped linearly onto the width range, clamped at both ends.
SPINE_PAGES_MIN = 80
SPINE_PAGES_MAX = 900


def cover_upload_to(instance: Book, filename: str) -> str:
    ext = posixpath.splitext(filename)[1].lstrip(".").lower() or "jpg"
    if ext == "jpeg":
        ext = "jpg"
    return timezone.now().strftime(f"covers/%Y/%m/{images.random_filename(ext)}")


def thumb_upload_to(instance: Book, filename: str) -> str:
    return timezone.now().strftime(f"covers/thumbs/%Y/%m/{images.random_filename('webp')}")


class Genre(models.Model):
    name = models.CharField(_("name"), max_length=80)
    slug = models.SlugField(_("slug"), max_length=80, unique=True)
    order = models.PositiveIntegerField(_("order"), default=0, db_index=True)

    class Meta:
        ordering = ("order", "slug")
        verbose_name = _("genre")
        verbose_name_plural = _("genres")

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = unique_slug(Genre, self.name_uz or self.name, exclude_pk=self.pk, fallback="genre")
        super().save(*args, **kwargs)


class BookQuerySet(models.QuerySet):
    def published(self) -> BookQuerySet:
        return self.filter(is_published=True)

    def shelf_order(self) -> BookQuerySet:
        return self.order_by("order", "-created_at", "pk")


class Book(models.Model):
    class Status(models.TextChoices):
        READ = "read", _("Read")
        READING = "reading", _("Reading")
        WANT_TO_READ = "want_to_read", _("Want to read")

    title = models.CharField(_("title"), max_length=200)
    slug = models.SlugField(
        _("slug"),
        max_length=220,
        unique=True,
        blank=True,
        help_text=_("Leave empty to generate it from the Uzbek title."),
    )
    author = models.CharField(_("author"), max_length=160)
    year_published = models.SmallIntegerField(
        _("year published"),
        null=True,
        blank=True,
        validators=[MinValueValidator(-3000), MaxValueValidator(2100)],
    )
    genre = models.ForeignKey(Genre, on_delete=models.PROTECT, related_name="books", verbose_name=_("genre"))
    pages = models.PositiveIntegerField(
        _("pages"), null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(20000)]
    )
    synopsis = models.TextField(_("synopsis"), help_text=_("A short description of the book."))
    my_review = models.TextField(_("my review"), blank=True)
    favorite_quote = models.CharField(_("favourite quote"), max_length=600, blank=True)
    rating = models.PositiveSmallIntegerField(
        _("rating"),
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text=_("From 1 to 5."),
    )
    status = models.CharField(_("status"), max_length=20, choices=Status.choices, default=Status.READ)

    cover = models.ImageField(
        _("cover"),
        upload_to=cover_upload_to,
        validators=[FileExtensionValidator(images.ALLOWED_EXTENSIONS), images.validate_cover],
        help_text=_("JPG, PNG or WebP, up to 5 MB."),
    )
    cover_thumb = models.ImageField(_("cover thumbnail"), upload_to=thumb_upload_to, editable=False, blank=True)
    cover_color = models.CharField(
        _("cover colour"),
        max_length=7,
        editable=False,
        blank=True,
        help_text=_("Dominant colour extracted from the cover."),
    )
    cover_source = models.CharField(
        _("cover source"),
        max_length=40,
        editable=False,
        blank=True,
        help_text=_("Where the cover came from: empty for an upload, “placeholder” or “openlibrary:<id>”."),
    )
    spine_color = models.CharField(
        _("spine colour"),
        max_length=7,
        blank=True,
        validators=[hex_color_validator],
        help_text=_("Leave empty to use the cover's dominant colour."),
    )
    spine_text_color = models.CharField(
        _("spine text colour"),
        max_length=7,
        blank=True,
        validators=[hex_color_validator],
        help_text=_("Leave empty to pick black or white automatically."),
    )

    external_url = models.URLField(_("external link"), blank=True, help_text=_("Where to buy or read it."))
    order = models.IntegerField(_("order"), default=0, db_index=True, help_text=_("Lower comes first."))
    is_published = models.BooleanField(_("published"), default=True, db_index=True)
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated"), auto_now=True)

    objects = BookQuerySet.as_manager()

    class Meta:
        ordering = ("order", "-created_at", "pk")
        verbose_name = _("book")
        verbose_name_plural = _("books")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__isnull=True) | models.Q(rating__gte=1, rating__lte=5),
                name="book_rating_1_to_5",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    # -- lifecycle ---------------------------------------------------------
    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = unique_slug(Book, self.title_uz or self.title, exclude_pk=self.pk, fallback="book")

        old_cover = getattr(self, "_loaded_cover", None) or None
        old_thumb = getattr(self, "_loaded_thumb", None) or None
        new_cover = bool(self.cover) and (not self.cover._committed or str(self.cover) != old_cover)
        if new_cover:
            # Code that sets a cover (seed, Open Library) says where it came
            # from; a cover uploaded in the admin has no source.
            self.cover_source = getattr(self, "_cover_source", "")
            self._cover_source = ""
        if new_cover or (self.cover and not self.cover_thumb):
            self._process_cover()

        super().save(*args, **kwargs)

        self._loaded_cover = str(self.cover) if self.cover else None
        self._loaded_thumb = str(self.cover_thumb) if self.cover_thumb else None
        stale = []
        if old_cover and old_cover != self._loaded_cover:
            stale.append(old_cover)
        if old_thumb and old_thumb != self._loaded_thumb:
            stale.append(old_thumb)
        if stale:
            storage = self.cover.storage
            transaction.on_commit(lambda: _delete_files(storage, stale))

    def get_absolute_url(self) -> str:
        return reverse("books:detail", kwargs={"slug": self.slug})

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_cover = instance.__dict__.get("cover") and str(instance.__dict__["cover"])
        instance._loaded_thumb = instance.__dict__.get("cover_thumb") and str(instance.__dict__["cover_thumb"])
        return instance

    def _process_cover(self) -> None:
        """Regenerate the WebP thumbnail and the cover's dominant colour."""
        stored = self.cover._committed
        cover_file = self.cover.open("rb") if stored else self.cover.file
        try:
            thumb = images.make_thumbnail(cover_file)
            self.cover_color = images.extract_dominant_color(cover_file)
        finally:
            if stored:
                self.cover.close()
            else:
                cover_file.seek(0)
        # save=False: the outer save() writes the row once.
        self.cover_thumb.save(thumb.name, thumb, save=False)

    # -- shelf presentation ------------------------------------------------
    @property
    def spine_bg(self) -> str:
        return (self.spine_color or self.cover_color or images.FALLBACK_SPINE).upper()

    @property
    def spine_fg(self) -> str:
        return (self.spine_text_color or images.pick_text_color(self.spine_bg)).upper()

    @property
    def spine_width(self) -> int:
        """Spine thickness in px derived from the page count."""
        if not self.pages:
            return SPINE_DEFAULT_WIDTH
        pages = min(max(self.pages, SPINE_PAGES_MIN), SPINE_PAGES_MAX)
        ratio = (pages - SPINE_PAGES_MIN) / (SPINE_PAGES_MAX - SPINE_PAGES_MIN)
        return round(SPINE_MIN_WIDTH + ratio * (SPINE_MAX_WIDTH - SPINE_MIN_WIDTH))

    @property
    def author_initials(self) -> str:
        parts = [p for p in self.author.replace(".", " ").split() if p[:1].isalpha()]
        if not parts:
            return ""
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()


def unique_slug(model: type[models.Model], text: str, *, exclude_pk=None, fallback: str) -> str:
    max_length = model._meta.get_field("slug").max_length - 6
    base = slugify(text)[:max_length].strip("-") or fallback
    candidate, n = base, 2
    qs = model._default_manager.all()
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    while qs.filter(slug=candidate).exists():
        candidate = f"{base}-{n}"
        n += 1
    return candidate


def _delete_files(storage, names: list[str]) -> None:
    for name in names:
        with contextlib.suppress(OSError):  # already gone / permissions
            storage.delete(name)
