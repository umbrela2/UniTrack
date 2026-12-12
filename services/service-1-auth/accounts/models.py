from django.db import models
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.utils import timezone

from .managers import UserManager


ROLE_NORMALIZATION = {
    "STUDENT": "STUDENT",
    "ETUDIANT": "STUDENT",
    "ÉTUDIANT": "STUDENT",
    "PROFESSOR": "PROFESSOR",
    "TEACHER": "PROFESSOR",
    "ENSEIGNANT": "PROFESSOR",
    "PROFESSEUR": "PROFESSOR",
    "ADMIN": "ADMIN",
    "ADMINISTRATEUR": "ADMIN",
    "ADMINISTRATOR": "ADMIN",
    "SUPERVISOR": "SUPERVISOR",
    "SUPERVISEUR": "SUPERVISOR",
}


def normalize_role(raw_role: str) -> str:
    if not raw_role:
        return "STUDENT"
    key = str(raw_role).strip().upper()
    return ROLE_NORMALIZATION.get(key, key)


class User(AbstractBaseUser, PermissionsMixin):

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Department Administrator"
        SUPERVISOR = "SUPERVISOR", "Faculty Supervisor"
        PROFESSOR = "PROFESSOR", "Professor"
        TEACHER = "TEACHER", "Teacher (Legacy Alias)"
        STUDENT = "STUDENT", "Student"

    email = models.EmailField(
        unique=True,
        max_length=255,
    )
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
    )
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=False)
    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        if self.role:
            self.role = normalize_role(self.role)
        super().save(*args, **kwargs)

    @property
    def canonical_role(self) -> str:
        return normalize_role(self.role)

    def __str__(self):
        return f"{self.email} ({self.canonical_role})"
