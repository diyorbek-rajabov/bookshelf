from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Book


class StaticSitemap(Sitemap):
    i18n = True
    alternates = True
    changefreq = "weekly"

    def items(self) -> list[str]:
        return ["books:home", "books:about"]

    def location(self, item: str) -> str:
        return reverse(item)


class BookSitemap(Sitemap):
    i18n = True
    alternates = True
    changefreq = "monthly"

    def items(self):
        return Book.objects.published().order_by("pk")

    def lastmod(self, obj: Book):
        return obj.updated_at


sitemaps = {"pages": StaticSitemap, "books": BookSitemap}
