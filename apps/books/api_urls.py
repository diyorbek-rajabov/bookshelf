from rest_framework.routers import SimpleRouter

from .api import BookViewSet, GenreViewSet

app_name = "api"

router = SimpleRouter()
router.register("books", BookViewSet, basename="book")
router.register("genres", GenreViewSet, basename="genre")

urlpatterns = router.urls
