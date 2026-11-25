from django.contrib import admin

from .models import EmailOTP, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("full_name", "email", "is_staff", "email_verified", "date_joined")
    list_filter = ("is_staff", "email_verified", "is_active")
    search_fields = ("full_name", "email")
    fields = ("email", "full_name", "address", "mobile", "birth_date",
              "email_verified", "is_active", "is_staff", "is_superuser")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.set_unusable_password()  # staff sign in with an emailed code too
        super().save_model(request, obj, form, change)


@admin.register(EmailOTP)
class EmailOTPAdmin(admin.ModelAdmin):
    list_display = ("email", "purpose", "attempts", "consumed", "created_at")
    list_filter = ("purpose", "consumed")
    search_fields = ("email",)
    readonly_fields = ("email", "purpose", "code_hash", "attempts", "consumed", "created_at")

    def has_add_permission(self, request):
        return False
