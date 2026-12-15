from django.urls import path

from config.views import health

urlpatterns = [
    path("api/health/", health, name="health"),
]

handler404 = "config.views.not_found"
