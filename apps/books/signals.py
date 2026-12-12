"""Remove a book's image files from storage once the row is really gone."""

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Book, _delete_files


@receiver(post_delete, sender=Book, dispatch_uid="books_delete_cover_files")
def delete_cover_files(sender, instance: Book, **kwargs) -> None:
    names = [str(f) for f in (instance.cover, instance.cover_thumb) if f]
    if names:
        storage = instance.cover.storage
        transaction.on_commit(lambda: _delete_files(storage, names))
