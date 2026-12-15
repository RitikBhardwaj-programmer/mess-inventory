from django.urls import include, path

from config.views import health

urlpatterns = [
    path("api/health/", health, name="health"),
    path("api/", include("accounts.urls")),
    path("api/", include("catalog.urls")),
]

handler404 = "config.views.not_found"
