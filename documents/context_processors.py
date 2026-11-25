from django.conf import settings


def site(request):
    return {"BARANGAY": settings.BARANGAY}
