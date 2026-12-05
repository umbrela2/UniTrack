"""
Vérification locale des JWT émis par S1 (Auth).
Supporte HS256 (JWT_SECRET partagé) et RS256 (clé publique).
Normalise les rôles canoniques (STUDENT, PROFESSOR, ADMIN, SUPERVISOR)
et leurs alias (student, teacher, enseignant, etudiant, superviseur).
"""
import jwt
from django.conf import settings
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

ROLE_MAP = {
    "student": "student",
    "etudiant": "student",
    "étudiant": "student",
    "teacher": "teacher",
    "professor": "teacher",
    "enseignant": "teacher",
    "professeur": "teacher",
    "admin": "admin",
    "administrateur": "admin",
    "administrator": "admin",
    "supervisor": "supervisor",
    "superviseur": "supervisor",
}

_public_key = None


def get_verification_key():
    alg = getattr(settings, "JWT_ALGORITHM", "HS256")
    if alg.startswith(("RS", "ES")):
        global _public_key
        if _public_key is None:
            try:
                _public_key = settings.JWT_PUBLIC_KEY_PATH.read_text()
            except FileNotFoundError:
                raise AuthenticationFailed("Clé publique JWT introuvable sur le serveur.")
        return _public_key
    return settings.JWT_SECRET


class TokenUser:
    """Utilisateur léger construit à partir du token (aucune requête en base)."""

    is_authenticated = True
    is_anonymous = False

    def __init__(self, payload, normalized_role, raw_token=""):
        self.id = str(payload.get("sub") or payload.get("user_id"))
        self.role = normalized_role
        self.email = payload.get("email", "")
        self.department_id = payload.get("department_id")
        self.payload = payload
        self.raw_token = raw_token

    def __str__(self):
        return f"{self.role}:{self.id}"


class JWTAuthentication(BaseAuthentication):
    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("En-tête Authorization invalide.")
        raw_token = parts[1].decode()
        alg = getattr(settings, "JWT_ALGORITHM", "HS256")
        try:
            payload = jwt.decode(
                raw_token,
                get_verification_key(),
                algorithms=[alg],
                options={"require": ["exp"]},
            )
        except jwt.ExpiredSignatureError:
            raise AuthenticationFailed("Token expiré.")
        except jwt.InvalidTokenError:
            raise AuthenticationFailed("Token invalide.")

        if not (payload.get("sub") or payload.get("user_id")):
            raise AuthenticationFailed("Identifiant utilisateur absent dans le token.")

        raw_role = str(payload.get("role", "")).strip().lower()
        normalized_role = ROLE_MAP.get(raw_role)
        if not normalized_role:
            raise AuthenticationFailed("Rôle absent ou inconnu dans le token.")

        return (TokenUser(payload, normalized_role, raw_token=raw_token), payload)

    def authenticate_header(self, request):
        return "Bearer"


try:
    from drf_spectacular.extensions import OpenApiAuthenticationExtension

    class JWTScheme(OpenApiAuthenticationExtension):
        target_class = "core.jwt_verification.JWTAuthentication"
        name = "bearerAuth"

        def get_security_definition(self, auto_schema):
            return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
except ImportError:
    pass
