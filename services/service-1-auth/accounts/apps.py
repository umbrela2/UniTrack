import sys
from django.apps import AppConfig

SKIP_COMMANDS = {"migrate", "makemigrations", "test", "collectstatic", "provision_admin", "shell"}


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"

    def ready(self):
        if any(cmd in sys.argv for cmd in SKIP_COMMANDS):
            return
        from .consul_client import register_service

        register_service()
