from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from reports.views import HealthView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/statistics/', include('reports.urls')),
    path('api/reports/', include('reports.urls')),
    path('health/', HealthView.as_view(), name='health'),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/statistics/schema/', SpectacularAPIView.as_view(), name='statistics-schema'),
    path('api/statistics/docs/', SpectacularSwaggerView.as_view(url_name='statistics-schema'), name='statistics-swagger-ui'),
]
