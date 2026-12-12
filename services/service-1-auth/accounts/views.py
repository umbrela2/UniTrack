import secrets

from django.contrib.auth import get_user_model
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenRefreshView

from .permissions import HasCompletedPasswordChange, IsAdminRole
from .serializers import (
    AdminCreateUserSerializer,
    AdminResetPasswordSerializer,
    AdminUserStatusSerializer,
    ChangePasswordSerializer,
    LoginSerializer,
    LogoutSerializer,
)
from .tokens import UniTrackRefreshToken, UniTrackTokenRefreshSerializer

User = get_user_model()


def _serialize_user(user):
    return {
        "id": user.id,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "role": user.canonical_role,
        "is_active": user.is_active,
        "must_change_password": user.must_change_password,
        "date_joined": user.date_joined.isoformat() if user.date_joined else None,
    }


def health_check(request):
    try:
        connection.ensure_connection()
    except Exception:
        return JsonResponse({"status": "down", "service": "service-1-auth"}, status=503)
    return JsonResponse({"status": "ok", "service": "service-1-auth"}, status=200)


class UniTrackTokenRefreshView(TokenRefreshView):
    serializer_class = UniTrackTokenRefreshSerializer


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(
            data=request.data,
            context={"request": request},
        )
        if serializer.is_valid():
            user = serializer.validated_data["user"]
            refresh = UniTrackRefreshToken.for_user(user)
            return Response(
                {
                    "message": "Login successful",
                    "user": _serialize_user(user),
                    "access": str(refresh.access_token),
                    "refresh": str(refresh),
                },
                status=status.HTTP_200_OK,
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(_serialize_user(request.user))


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"message": "Logout successful"}, status=status.HTTP_200_OK)


class AdminCreateUserView(APIView):
    permission_classes = [IsAdminRole, HasCompletedPasswordChange]

    def post(self, request):
        serializer = AdminCreateUserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        payload = {
            "message": "User created successfully",
            "user": _serialize_user(user),
        }
        if serializer.temporary_password:
            payload["temporary_password"] = serializer.temporary_password

        return Response(payload, status=status.HTTP_201_CREATED)


class AdminUserListView(APIView):
    permission_classes = [IsAdminRole, HasCompletedPasswordChange]

    def get(self, request):
        qs = User.objects.all().order_by("-date_joined")
        role = request.query_params.get("role")
        if role:
            qs = qs.filter(role=role.strip().upper())
        return Response([_serialize_user(u) for u in qs], status=status.HTTP_200_OK)


class AdminUserStatusView(APIView):
    permission_classes = [IsAdminRole, HasCompletedPasswordChange]

    def patch(self, request, user_id):
        target = get_object_or_404(User, pk=user_id)
        if target.id == request.user.id:
            return Response(
                {"detail": "You cannot change your own active status."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = AdminUserStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target.is_active = serializer.validated_data["is_active"]
        target.save(update_fields=["is_active"])
        return Response({"user": _serialize_user(target)}, status=status.HTTP_200_OK)


class AdminResetPasswordView(APIView):
    permission_classes = [IsAdminRole, HasCompletedPasswordChange]

    def post(self, request, user_id):
        target = get_object_or_404(User, pk=user_id)
        serializer = AdminResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        raw_pwd = (serializer.validated_data.get("new_password") or "").strip()
        generated = False
        if not raw_pwd:
            raw_pwd = secrets.token_urlsafe(12)
            generated = True

        target.set_password(raw_pwd)
        target.must_change_password = serializer.validated_data.get("must_change_password", True)
        target.failed_login_attempts = 0
        target.locked_until = None
        target.save(
            update_fields=[
                "password",
                "must_change_password",
                "failed_login_attempts",
                "locked_until",
            ]
        )
        resp = {
            "message": "Password reset successfully.",
            "user": _serialize_user(target),
        }
        if generated:
            resp["temporary_password"] = raw_pwd
        return Response(resp, status=status.HTTP_200_OK)


class AdminDeleteUserView(APIView):
    """Used by S2 rollback or admin account removal."""

    permission_classes = [IsAdminRole, HasCompletedPasswordChange]

    def delete(self, request, user_id):
        target = get_object_or_404(User, pk=user_id)
        if target.id == request.user.id or target.canonical_role == "ADMIN":
            return Response(
                {"detail": "Cannot delete administrator account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if request.query_params.get("hard") == "true":
            target.delete()
        else:
            target.is_active = False
            target.save(update_fields=["is_active"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"message": "Password changed successfully"},
            status=status.HTTP_200_OK,
        )
