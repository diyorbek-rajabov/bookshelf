"""Root URL configuration.

* ``/<lang>/...``      – public pages (uz / ru / en), via i18n_patterns
* ``/<lang>/api/...``  – read-only API in the URL's language
* ``/api/...``         – same API, language from Accept-Language
* ``/<ADMIN_URL>``     – admin, path configured in .env
"""

from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django.views.generic import RedirectView

from apps.books.sitemaps import sitemaps
from apps.books.views import robots_txt

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("api/", include("apps.books.api_urls", namespace="api")),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("robots.txt", robots_txt, name="robots"),
    path("favicon.ico", RedirectView.as_view(url=settings.STATIC_URL + "favicon.svg", permanent=True)),
]

urlpatterns += i18n_patterns(
    path("api/", include("apps.books.api_urls", namespace="api-i18n")),
    path("", include("apps.books.urls", namespace="books")),
    prefix_default_language=True,
)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
