from datetime import timedelta
import secrets

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import normalize_role

User = get_user_model()


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = attrs["email"].strip().lower()
        password = attrs["password"]

        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            raise serializers.ValidationError("Invalid email or password.")

        now = timezone.now()

        if user.locked_until and user.locked_until > now:
            raise serializers.ValidationError(
                "Account temporarily locked. Try again later."
            )

        if user.locked_until and user.locked_until <= now:
            user.locked_until = None
            user.failed_login_attempts = 0
            user.save(update_fields=["locked_until", "failed_login_attempts"])

        authenticated_user = authenticate(
            request=self.context.get("request"),
            email=email,
            password=password,
        )

        if not authenticated_user:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= 5:
                user.locked_until = now + timedelta(minutes=15)
            user.save(update_fields=["failed_login_attempts", "locked_until"])

            if user.locked_until:
                raise serializers.ValidationError(
                    "Too many failed attempts. Account locked for 15 minutes."
                )
            raise serializers.ValidationError("Invalid email or password.")

        if not authenticated_user.is_active:
            raise serializers.ValidationError("This account is inactive.")

        authenticated_user.failed_login_attempts = 0
        authenticated_user.locked_until = None
        authenticated_user.save(update_fields=["failed_login_attempts", "locked_until"])

        attrs["user"] = authenticated_user
        return attrs


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()

    def validate(self, attrs):
        try:
            token = RefreshToken(attrs["refresh"])
            if str(token["user_id"]) != str(self.context["request"].user.id):
                raise serializers.ValidationError(
                    {"refresh": "This token does not belong to the logged-in user."}
                )
            self.token = token
        except TokenError:
            raise serializers.ValidationError(
                {"refresh": "Invalid or expired refresh token."}
            )
        return attrs

    def save(self, **kwargs):
        self.token.blacklist()


class AdminCreateUserSerializer(serializers.ModelSerializer):
    role = serializers.CharField()
    password = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
        min_length=8,
    )
    must_change_password = serializers.BooleanField(required=False)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "role",
            "password",
            "must_change_password",
        ]
        read_only_fields = ["id"]

    def validate_email(self, value):
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_role(self, value):
        canonical = normalize_role(value)
        if canonical not in ("STUDENT", "PROFESSOR", "SUPERVISOR"):
            raise serializers.ValidationError(
                "Role must be STUDENT, PROFESSOR, or SUPERVISOR. ADMIN accounts cannot be created via API."
            )
        return canonical

    def create(self, validated_data):
        raw_password = validated_data.pop("password", "") or ""
        explicit_must_change = validated_data.pop("must_change_password", None)

        if raw_password.strip():
            password = raw_password.strip()
            must_change = False if explicit_must_change is None else explicit_must_change
            self.temporary_password = None
        else:
            password = secrets.token_urlsafe(12)
            must_change = True if explicit_must_change is None else explicit_must_change
            self.temporary_password = password

        user = User.objects.create_user(
            password=password,
            must_change_password=must_change,
            **validated_data,
        )
        return user


class AdminUserStatusSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()


class AdminResetPasswordSerializer(serializers.Serializer):
    new_password = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
        min_length=8,
    )
    must_change_password = serializers.BooleanField(required=False, default=True)


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(
        write_only=True,
        validators=[validate_password],
    )
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["old_password"]):
            raise serializers.ValidationError(
                {"old_password": "Current password is incorrect."}
            )
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "Passwords do not match."}
            )
        if attrs["old_password"] == attrs["new_password"]:
            raise serializers.ValidationError(
                {"new_password": "New password must be different."}
            )
        return attrs

    def save(self, **kwargs):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
        return user
