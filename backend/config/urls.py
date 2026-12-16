from django.urls import include, path, re_path

from config.views import health, spa

urlpatterns = [
    path("api/health/", health, name="health"),
    path("api/", include("accounts.urls")),
    path("api/", include("catalog.urls")),
    path("api/", include("stock.urls")),
    path("api/", include("reports.urls")),
    # Last: every other path is a page of the React app. Unknown /api/ paths still 404 in JSON.
    re_path(r"^(?!api(?:/|$)).*$", spa, name="spa"),
]

handler404 = "config.views.not_found"
