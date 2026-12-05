from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.urls import include, path, re_path
from django.views.static import serve
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

FRONTEND_DIR = settings.BASE_DIR / "frontend"


def health_check(request):
    try:
        connection.ensure_connection()
    except Exception:
        return JsonResponse({"status": "down", "service": "service-3-academic"}, status=503)
    return JsonResponse({"status": "ok", "service": "service-3-academic"}, status=200)


urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/academic/schema/", SpectacularAPIView.as_view(), name="academic-schema"),
    path("api/academic/docs/", SpectacularSwaggerView.as_view(url_name="academic-schema"), name="academic-swagger-ui"),
    path("api/academic/", include("academics.urls")),
    path("api/", include("academics.urls")),
    path("ui/", serve, {"path": "index.html", "document_root": FRONTEND_DIR}),
    re_path(r"^ui/(?P<path>.+)$", serve, {"document_root": FRONTEND_DIR}),
]
