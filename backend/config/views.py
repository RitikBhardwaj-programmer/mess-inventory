import logging

from django.db import DatabaseError, InterfaceError, connection
from django.http import JsonResponse
from django.views.defaults import page_not_found
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

logger = logging.getLogger(__name__)


def not_found(request, exception):
    """handler404: an unknown API path answers in JSON like the rest of the API."""
    if request.path_info.startswith("/api/"):
        return JsonResponse({"detail": "Not found."}, status=404)
    return page_not_found(request, exception)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    """Public liveness check: 200 only if the database answers a query."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except (DatabaseError, InterfaceError):
        # The reason goes to the log only: it can name the database host and user.
        logger.exception("Health check: the database is unavailable")
        return Response({"status": "error", "database": "unavailable"}, status=503)
    return Response({"status": "ok", "database": "ok"})
