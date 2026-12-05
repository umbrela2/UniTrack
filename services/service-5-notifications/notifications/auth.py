import jwt
from django.conf import settings
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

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

    @property
    def is_admin(self):
        return self.role == "ADMIN"

    @property
    def is_supervisor(self):
        return self.role == "SUPERVISOR"


class JWTAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Invalid Authorization header.")

        raw = parts[1].decode()
        try:
            payload = jwt.decode(
                raw,
                settings.JWT_SECRET,
                algorithms=[settings.JWT_ALGORITHM],
                options={"require": ["exp"]},
            )
        except jwt.ExpiredSignatureError:
            raise AuthenticationFailed("Token expired.")
        except jwt.InvalidTokenError:
            raise AuthenticationFailed("Invalid token.")

        uid = payload.get("sub") or payload.get("user_id")
        raw_role = str(payload.get("role", "")).strip().lower()
        role = ROLE_MAP.get(raw_role)
        if not uid or not role:
            raise AuthenticationFailed("Incomplete token claims.")

        return TokenUser(uid, role, email=payload.get("email", ""), claims=payload), raw
