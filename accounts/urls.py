from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(
        template_name="accounts/login.html", redirect_authenticated_user=True), name="login"),
    # Django's LogoutView only accepts POST, so logging out needs a form with a CSRF token.
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("signup/", views.signup, name="signup"),
    path("users/", views.user_list, name="users"),
    path("users/<int:pk>/role/", views.change_role, name="change_role"),
]
