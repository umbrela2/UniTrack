import jwt
from django.conf import settings
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

ROLE_MAP = {
    "admin": "ADMIN",
    "administrateur": "ADMIN",
    "administrator": "ADMIN",
    "supervisor": "SUPERVISOR",
    "superviseur": "SUPERVISOR",
    "professor": "PROFESSOR",
    "teacher": "PROFESSOR",
    "enseignant": "PROFESSOR",
    "professeur": "PROFESSOR",
    "student": "STUDENT",
    "etudiant": "STUDENT",
    "étudiant": "STUDENT",
}


class TokenUser:
    is_authenticated = True
    is_anonymous = False

    def __init__(self, user_id, role, email="", claims=None):
        self.id = str(user_id)
        self.role = role
        self.email = email
        self.claims = claims or {}


class JWTAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("En-tête Authorization invalide.")

        raw = parts[1].decode()
        try:
            payload = jwt.decode(
                raw,
                settings.JWT_SIGNING_KEY,
                algorithms=[getattr(settings, "JWT_ALGORITHM", "HS256")],
                options={"require": ["exp"]},
            )
        except jwt.ExpiredSignatureError:
            raise AuthenticationFailed("Token expiré.")
        except jwt.InvalidTokenError:
            raise AuthenticationFailed("Token invalide.")

        uid = payload.get("sub") or payload.get("user_id")
        role = ROLE_MAP.get(str(payload.get("role", "")).strip().lower())
        if not uid or not role:
            raise AuthenticationFailed("Claims du token incomplets.")

        return TokenUser(uid, role, email=payload.get("email", ""), claims=payload), raw


class IsAdminOrSupervisor(BasePermission):
    def has_permission(self, request, view):
        if not getattr(settings, "REQUIRE_AUTH", True):
            return True
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "role", None) in ("ADMIN", "SUPERVISOR")
        )


class IsAdminOnly(BasePermission):
    def has_permission(self, request, view):
        if not getattr(settings, "REQUIRE_AUTH", True):
            return True
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "role", None) == "ADMIN"
        )
