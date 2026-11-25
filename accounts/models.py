from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()  # residents sign in with an emailed code
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("email_verified", True)
        return self._create(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """A resident or a barangay staff member. The email address is the login."""

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    address = models.CharField("Purok / street address", max_length=255, blank=True)
    mobile = models.CharField(max_length=20, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    email_verified = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(
        "barangay staff", default=False,
        help_text="Can use the staff request queue.",
    )
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["full_name"]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

    def get_full_name(self):
        return self.full_name

    def get_short_name(self):
        return self.first_name

    @property
    def first_name(self):
        parts = self.full_name.split()
        return parts[0] if parts else self.email.split("@")[0]


class EmailOTP(models.Model):
    """A one-time code emailed to someone. Only a hash of the code is stored."""

    SIGNUP = "signup"
    LOGIN = "login"
    PURPOSES = [(SIGNUP, "Sign up"), (LOGIN, "Sign in")]

    email = models.EmailField(db_index=True)
    purpose = models.CharField(max_length=10, choices=PURPOSES)
    code_hash = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["email", "purpose", "-created_at"])]

    @property
    def expires_at(self):
        return self.created_at + timedelta(seconds=settings.OTP_TTL_SECONDS)

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at
