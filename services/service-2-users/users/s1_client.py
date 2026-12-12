import logging
import requests
from django.conf import settings
from rest_framework.exceptions import APIException, ValidationError

logger = logging.getLogger(__name__)


class AuthServiceUnavailable(APIException):
    status_code = 502
    default_detail = "Service d'authentification (S1) indisponible."
    default_code = "auth_service_unavailable"


ROLE_TO_S1 = {
    "student": "STUDENT",
    "teacher": "PROFESSOR",
    "professor": "PROFESSOR",
    "supervisor": "SUPERVISOR",
    "admin": "ADMIN",
}


def _auth_base_url():
    return (getattr(settings, "AUTH_SERVICE_URL", "") or "").rstrip("/")


def _headers(request):
    auth = request.headers.get("Authorization") if request else ""
    if not auth and request and getattr(request.user, "raw_token", ""):
        auth = f"Bearer {request.user.raw_token}"
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = auth
    return headers


def create_auth_account(request, *, email, first_name, last_name, role, password=None):
    """Creates credentials in S1 Auth & Security. Returns dict or None if S1 URL is unset."""
    base = _auth_base_url()
    if not base:
        return None

    payload = {
        "email": email,
        "first_name": first_name,
        "last_name": last_name,
        "role": ROLE_TO_S1.get(str(role).lower(), str(role).upper()),
    }
    if password:
        payload["password"] = password

    try:
        resp = requests.post(
            f"{base}/api/auth/users/create/",
            json=payload,
            headers=_headers(request),
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.error("S1 create_auth_account failed: %s", exc)
        raise AuthServiceUnavailable()

    if resp.status_code in (200, 201):
        return resp.json()

    if resp.status_code == 400:
        try:
            detail = resp.json()
        except ValueError:
            detail = {"detail": resp.text}
        raise ValidationError(detail)

    logger.error("S1 create_auth_account unexpected status %s: %s", resp.status_code, resp.text)
    raise AuthServiceUnavailable(detail=f"S1 Auth error ({resp.status_code}).")


def rollback_auth_account(request, auth_user_id):
    base = _auth_base_url()
    if not base or not auth_user_id:
        return
    try:
        requests.delete(
            f"{base}/api/auth/users/{auth_user_id}/?hard=true",
            headers=_headers(request),
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.warning("S1 rollback failed for auth_user_id=%s: %s", auth_user_id, exc)


def update_auth_status(request, auth_user_id, is_active):
    base = _auth_base_url()
    if not base or not auth_user_id:
        return None
    try:
        resp = requests.patch(
            f"{base}/api/auth/users/{auth_user_id}/status/",
            json={"is_active": bool(is_active)},
            headers=_headers(request),
            timeout=5,
        )
        if resp.status_code == 200:
            return resp.json()
        logger.warning("S1 status update returned %s: %s", resp.status_code, resp.text)
    except requests.RequestException as exc:
        logger.error("S1 status update error: %s", exc)
        raise AuthServiceUnavailable()
    return None


def reset_auth_password(request, auth_user_id, new_password=None, must_change_password=True):
    base = _auth_base_url()
    if not base or not auth_user_id:
        raise AuthServiceUnavailable(
            detail="Compte non lié à S1 ou AUTH_SERVICE_URL non configuré."
        )
    payload = {"must_change_password": bool(must_change_password)}
    if new_password:
        payload["new_password"] = new_password
    try:
        resp = requests.post(
            f"{base}/api/auth/users/{auth_user_id}/reset-password/",
            json=payload,
            headers=_headers(request),
            timeout=5,
        )
    except requests.RequestException as exc:
        logger.error("S1 reset password error: %s", exc)
        raise AuthServiceUnavailable()

    if resp.status_code == 200:
        return resp.json()
    if resp.status_code == 400:
        try:
            detail = resp.json()
        except ValueError:
            detail = {"detail": resp.text}
        raise ValidationError(detail)
    raise AuthServiceUnavailable(detail=f"S1 reset password failed ({resp.status_code}).")
