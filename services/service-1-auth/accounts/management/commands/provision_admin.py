import os
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Idempotently provisions the initial ADMIN account (and optional SUPERVISOR account) "
        "from environment variables or CLI flags. Never hardcodes credentials."
    )

    def add_arguments(self, parser):
        parser.add_argument("--email", type=str, help="Administrator email (defaults to INITIAL_ADMIN_EMAIL)")
        parser.add_argument("--password", type=str, help="Administrator password (defaults to INITIAL_ADMIN_PASSWORD)")
        parser.add_argument("--first-name", type=str, help="Administrator first name")
        parser.add_argument("--last-name", type=str, help="Administrator last name")
        parser.add_argument(
            "--role",
            type=str,
            default="ADMIN",
            choices=["ADMIN", "SUPERVISOR"],
            help="Role to provision (ADMIN or SUPERVISOR)",
        )
        parser.add_argument(
            "--if-env-set",
            action="store_true",
            help="Skip silently without error if INITIAL_ADMIN_EMAIL/PASSWORD are not set in env.",
        )

    def _provision_account(self, email, password, first_name, last_name, role):
        User = get_user_model()
        normalized_email = email.strip().lower()
        existing = User.objects.filter(email__iexact=normalized_email).first()
        if existing:
            self.stdout.write(
                self.style.WARNING(
                    f"[{role}] Account '{normalized_email}' already exists (id={existing.id}). Skipping."
                )
            )
            return existing, False

        if len(password) < 8:
            raise CommandError("Password must be at least 8 characters long.")

        is_admin = role == "ADMIN"
        user = User.objects.create_user(
            email=normalized_email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            role=role,
            is_active=True,
            is_staff=is_admin,
            is_superuser=is_admin,
            must_change_password=False,
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"[{role}] Provisioned account '{normalized_email}' (id={user.id})."
            )
        )
        return user, True

    def handle(self, *args, **options):
        role = options["role"]
        email = options.get("email") or os.getenv("INITIAL_ADMIN_EMAIL", "").strip()
        password = options.get("password") or os.getenv("INITIAL_ADMIN_PASSWORD", "").strip()
        first_name = options.get("first_name") or os.getenv("INITIAL_ADMIN_FIRST_NAME", "Department").strip()
        last_name = options.get("last_name") or os.getenv("INITIAL_ADMIN_LAST_NAME", "Administrator").strip()

        if not email or not password:
            if options["if_env_set"]:
                self.stdout.write(
                    self.style.WARNING(
                        "INITIAL_ADMIN_EMAIL / INITIAL_ADMIN_PASSWORD not set; skipping auto-provisioning."
                    )
                )
                return
            raise CommandError(
                "Both --email (or INITIAL_ADMIN_EMAIL) and --password (or INITIAL_ADMIN_PASSWORD) are required."
            )

        self._provision_account(email, password, first_name, last_name, role)

        # Optional initial Faculty Supervisor provisioning from env vars
        sup_email = os.getenv("INITIAL_SUPERVISOR_EMAIL", "").strip()
        sup_password = os.getenv("INITIAL_SUPERVISOR_PASSWORD", "").strip()
        if sup_email and sup_password and not options.get("email"):
            sup_first = os.getenv("INITIAL_SUPERVISOR_FIRST_NAME", "Faculty").strip()
            sup_last = os.getenv("INITIAL_SUPERVISOR_LAST_NAME", "Supervisor").strip()
            self._provision_account(sup_email, sup_password, sup_first, sup_last, "SUPERVISOR")
