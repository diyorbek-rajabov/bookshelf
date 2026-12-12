"""Replace generated placeholder covers with real covers from Open Library.

Usage::

    python manage.py fetch_covers                 # sample books (pinned cover ids)
    python manage.py fetch_covers --search        # also search for any other book
    python manage.py fetch_covers otkan-kunlar 1984 --force

Covers uploaded in the admin are never replaced unless ``--force`` is given.
"""

from __future__ import annotations

import time

from django.core.management.base import BaseCommand

from apps.books.models import Book
from apps.books.services import openlibrary

from .seed_books import BOOKS

PAUSE_SECONDS = 0.3  # be polite to Open Library


class Command(BaseCommand):
    help = "Replace placeholder covers with real covers from Open Library."

    def add_arguments(self, parser) -> None:
        parser.add_argument("slugs", nargs="*", help="Only these books (by slug).")
        parser.add_argument("--search", action="store_true", help="Search Open Library for books without a pinned id.")
        parser.add_argument("--force", action="store_true", help="Also replace covers uploaded in the admin.")

    def handle(self, *args, slugs: list[str], search: bool, force: bool, **options) -> None:
        pinned = {b["slug"]: b.get("ol_cover") for b in BOOKS}
        books = Book.objects.order_by("order", "pk")
        if slugs:
            books = books.filter(slug__in=slugs)

        done = skipped = failed = 0
        for book in books:
            label = f"{book.slug}:"
            if book.cover and not book.cover_source and not force:
                self.stdout.write(f"{label} skipped (uploaded cover; use --force)")
                skipped += 1
                continue
            try:
                cover_id = pinned.get(book.slug)
                if not cover_id:
                    if not search:
                        self.stdout.write(f"{label} skipped (no Open Library id; use --search)")
                        skipped += 1
                        continue
                    cover_id = openlibrary.cover_id_for(book)
                if book.cover_source == openlibrary.source_for(cover_id) and not force:
                    self.stdout.write(f"{label} already has cover {cover_id}")
                    skipped += 1
                    continue
                openlibrary.attach_cover(book, cover_id)
            except openlibrary.OpenLibraryError as exc:
                self.stderr.write(self.style.WARNING(f"{label} {exc}"))
                failed += 1
            else:
                self.stdout.write(self.style.SUCCESS(f"{label} cover {cover_id} ({book.cover_color})"))
                done += 1
            time.sleep(PAUSE_SECONDS)

        self.stdout.write(f"Updated {done}, skipped {skipped}, failed {failed}.")
