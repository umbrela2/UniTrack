import sys
from django.apps import AppConfig

SKIP_COMMANDS = {"migrate", "makemigrations", "test", "collectstatic", "shell"}


class NotificationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "notifications"

    def ready(self):
        if any(cmd in sys.argv for cmd in SKIP_COMMANDS):
            return
        if any("rabbitmq_consumer" in arg for arg in sys.argv):
            return
        from .consul_registry import register_service

        register_service()
