from django.contrib import admin
from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from notifications.views import (
    health_check,
    home_dashboard,
    list_notifications,
    mark_as_read,
    send_absence_alert,
    student_notifications,
    update_preferences,
)

urlpatterns = [
    path("", home_dashboard),
    path("health/", health_check, name="health"),
    path("admin/", admin.site.urls),
    path("api/notifications/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/notifications/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/notifications/", list_notifications, name="list-notifications"),
    path("api/notifications/alert/", send_absence_alert, name="send-absence-alert"),
    path("api/notifications/student/<int:etudiant_id>/", student_notifications, name="student-notifications"),
    path("api/notifications/preferences/", update_preferences, name="update-preferences"),
    path("api/notifications/read/<int:notif_id>/", mark_as_read, name="mark-as-read"),
]