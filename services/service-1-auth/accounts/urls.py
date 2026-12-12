from django.urls import path

from .views import (
    AdminCreateUserView,
    AdminDeleteUserView,
    AdminResetPasswordView,
    AdminUserListView,
    AdminUserStatusView,
    ChangePasswordView,
    LoginView,
    LogoutView,
    MeView,
    UniTrackTokenRefreshView,
)

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("me/", MeView.as_view(), name="me"),
    path("token/refresh/", UniTrackTokenRefreshView.as_view(), name="token_refresh"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("change-password/", ChangePasswordView.as_view(), name="change_password"),
    path("users/", AdminUserListView.as_view(), name="admin_list_users"),
    path("users/create/", AdminCreateUserView.as_view(), name="admin_create_user"),
    path("users/<int:user_id>/status/", AdminUserStatusView.as_view(), name="admin_user_status"),
    path("users/<int:user_id>/reset-password/", AdminResetPasswordView.as_view(), name="admin_reset_password"),
    path("users/<int:user_id>/", AdminDeleteUserView.as_view(), name="admin_delete_user"),
]