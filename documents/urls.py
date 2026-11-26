from django.urls import path

from . import views

app_name = "documents"

urlpatterns = [
    path("", views.home, name="home"),
    path("services/", views.services, name="services"),
    path("how-it-works/", views.how_it_works, name="how_it_works"),
    path("track/", views.track, name="track"),
    path("privacy/", views.privacy, name="privacy"),
    # residents
    path("my-requests/", views.dashboard, name="dashboard"),
    path("requests/new/", views.request_new, name="request_new"),
    path("requests/<str:reference>/", views.request_detail, name="request_detail"),
    path("requests/<str:reference>/cancel/", views.request_cancel, name="request_cancel"),
    path("requests/<str:reference>/resubmit/", views.request_resubmit, name="request_resubmit"),
    # staff
    path("staff/", views.staff_queue, name="staff_queue"),
    path("staff/records/", views.staff_records, name="staff_records"),
    path("staff/<str:reference>/", views.staff_detail, name="staff_detail"),
    path("staff/<str:reference>/id/", views.staff_id_file, name="staff_id"),
    path("staff/<str:reference>/remove/", views.staff_remove, name="staff_remove"),
]
