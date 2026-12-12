from django.db import transaction
from rest_framework import serializers

from core.jwt_verification import ROLE_MAP
from core.messaging.events import UserEvents
from core.messaging.publisher import publish_user_event

from .models import Role, StudentProfile, TeacherProfile, User
from .s1_client import create_auth_account, rollback_auth_account


class StudentProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentProfile
        fields = [
            "matricule",
            "group_id",
            "group_external_id",
            "group_label",
            "section_id",
            "date_of_birth",
            "place_of_birth",
        ]


class TeacherProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = TeacherProfile
        fields = ["professor_code", "grade"]


USER_FIELDS = [
    "id",
    "auth_user_id",
    "email",
    "first_name",
    "last_name",
    "role",
    "status",
    "language",
    "phone",
    "department_id",
    "department_external_id",
    "department_name",
    "student_profile",
    "teacher_profile",
    "created_at",
    "updated_at",
]


class UserSerializer(serializers.ModelSerializer):
    student_profile = StudentProfileSerializer(required=False, allow_null=True)
    teacher_profile = TeacherProfileSerializer(required=False, allow_null=True)
    initial_password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, min_length=8
    )
    temporary_password = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = User
        fields = USER_FIELDS + ["initial_password", "temporary_password"]
        read_only_fields = ["id", "auth_user_id", "status", "created_at", "updated_at", "temporary_password"]
        extra_kwargs = {"email": {"validators": []}}

    def get_temporary_password(self, obj):
        return getattr(self, "_temporary_password", None)

    def to_internal_value(self, data):
        mutable = data.copy() if hasattr(data, "copy") else dict(data)
        if "role" in mutable and mutable["role"]:
            normalized = ROLE_MAP.get(str(mutable["role"]).strip().lower())
            if normalized:
                mutable["role"] = normalized
        return super().to_internal_value(mutable)

    def validate_email(self, value):
        value = value.strip().lower()
        qs = User.all_objects.filter(email__iexact=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        existing = qs.first()
        if existing is not None:
            if existing.deleted_at is not None:
                raise serializers.ValidationError(
                    "Cet email appartient à un compte supprimé "
                    f"(id: {existing.id}). Restaurez-le avec "
                    "POST /api/users/{id}/restore/ au lieu de le recréer."
                )
            raise serializers.ValidationError("Un utilisateur avec cet email existe déjà.")
        return value

    def validate(self, attrs):
        for key in ("student_profile", "teacher_profile"):
            if attrs.get(key) is None:
                attrs.pop(key, None)

        if self.instance is None:
            role = attrs.get("role")
            if role == Role.ADMIN:
                raise serializers.ValidationError(
                    {"role": "Les comptes administrateurs ne peuvent pas être créés via cette API."}
                )
        else:
            role = self.instance.role
            if "role" in attrs and attrs["role"] != role:
                raise serializers.ValidationError({"role": "Le rôle ne peut pas être modifié."})

        has_student = "student_profile" in attrs
        has_teacher = "teacher_profile" in attrs

        if role == Role.STUDENT:
            if self.instance is None and not has_student:
                raise serializers.ValidationError({"student_profile": "Obligatoire pour un étudiant."})
            if has_teacher:
                raise serializers.ValidationError({"teacher_profile": "Interdit pour un étudiant."})
        elif role == Role.TEACHER:
            if has_student:
                raise serializers.ValidationError({"student_profile": "Interdit pour un enseignant."})
        elif has_student or has_teacher:
            raise serializers.ValidationError("Ce rôle n'a pas de profil spécifique.")
        return attrs

    def create(self, validated_data):
        student_data = validated_data.pop("student_profile", None)
        teacher_data = validated_data.pop("teacher_profile", None)
        initial_password = validated_data.pop("initial_password", None) or None
        request = self.context.get("request")

        # Coordinate credential creation in S1 Auth & Security first
        s1_result = create_auth_account(
            request,
            email=validated_data["email"],
            first_name=validated_data["first_name"],
            last_name=validated_data["last_name"],
            role=validated_data["role"],
            password=initial_password,
        )
        auth_user_id = None
        if s1_result and isinstance(s1_result.get("user"), dict):
            auth_user_id = str(s1_result["user"]["id"])
            validated_data["auth_user_id"] = auth_user_id
            self._temporary_password = s1_result.get("temporary_password")

        try:
            with transaction.atomic():
                user = User.objects.create(**validated_data)
                if student_data is not None:
                    StudentProfile.objects.create(user=user, **student_data)
                if teacher_data is not None:
                    TeacherProfile.objects.create(user=user, **teacher_data)
                publish_user_event(UserEvents.CREATED, user)
                return user
        except Exception:
            if auth_user_id:
                rollback_auth_account(request, auth_user_id)
            raise

    @transaction.atomic
    def update(self, instance, validated_data):
        validated_data.pop("initial_password", None)
        student_data = validated_data.pop("student_profile", None)
        teacher_data = validated_data.pop("teacher_profile", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        if student_data is not None:
            StudentProfile.objects.update_or_create(user=instance, defaults=student_data)
        if teacher_data is not None:
            TeacherProfile.objects.update_or_create(user=instance, defaults=teacher_data)
        fresh = User.objects.select_related("student_profile", "teacher_profile").get(pk=instance.pk)
        publish_user_event(UserEvents.UPDATED, fresh)
        return fresh


class MeSerializer(serializers.ModelSerializer):
    """Mon profil : seuls la langue et le téléphone sont modifiables."""

    student_profile = StudentProfileSerializer(read_only=True)
    teacher_profile = TeacherProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = USER_FIELDS
        read_only_fields = [
            f for f in USER_FIELDS
            if f not in ("language", "phone", "student_profile", "teacher_profile")
        ]
