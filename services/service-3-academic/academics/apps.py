import sys
from django.apps import AppConfig

SKIP_COMMANDS = {"test", "makemigrations", "migrate", "collectstatic", "shell", "declare_absences"}


class AcademicsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "academics"

    def ready(self):
        if any(cmd in sys.argv for cmd in SKIP_COMMANDS):
            return
        from .consul_client import register_in_consul

        register_in_consul()
