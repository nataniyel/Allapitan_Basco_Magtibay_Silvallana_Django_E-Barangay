from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("sign-in/", views.login_view, name="login"),
    path("sign-up/", views.register_view, name="register"),
    path("verify/", views.verify_view, name="verify"),
    path("verify/resend/", views.resend_view, name="resend"),
    path("verify/change-email/", views.change_email_view, name="change_email"),
    path("sign-out/", views.logout_view, name="logout"),
]
