from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Barangay e-Services Administration"
admin.site.site_title = "Barangay e-Services"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("", include("documents.urls")),
]
