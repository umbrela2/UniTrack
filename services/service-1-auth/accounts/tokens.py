from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken


class UniTrackRefreshToken(RefreshToken):
    """Refresh/Access token carrying cross-service UniTrack JWT claims."""

    @classmethod
    def for_user(cls, user):
        token = super().for_user(user)
        role = getattr(user, "canonical_role", user.role)
        token["sub"] = str(user.id)
        token["user_id"] = user.id
        token["role"] = role
        token["email"] = user.email
        token["first_name"] = user.first_name
        token["last_name"] = user.last_name
        return token


class UniTrackTokenRefreshSerializer(TokenRefreshSerializer):
    token_class = UniTrackRefreshToken
