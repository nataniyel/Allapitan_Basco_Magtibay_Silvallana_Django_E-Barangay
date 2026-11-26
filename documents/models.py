from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone


class DocumentType(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=120)
    short_description = models.TextField()
    requirements = models.TextField(help_text="One requirement per line.")
    fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    processing_days = models.PositiveSmallIntegerField(
        default=1, help_text="Working days before it can be picked up (1 = next open day)."
    )
    processing_label = models.CharField(max_length=60, help_text="e.g. Same day (2-4 hrs)")
    icon = models.CharField(max_length=30, default="file", help_text="Icon name from the icon set.")
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name

    @property
    def requirements_list(self):
        return [line.strip() for line in self.requirements.splitlines() if line.strip()]


class DocumentRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Under Review"
        FOR_PAYMENT = "for_payment", "Approved - Pay at Pickup"
        READY = "ready", "Ready for Release"
        COMPLETED = "completed", "Completed"
        REJECTED = "rejected", "Needs Attention"
        CANCELLED = "cancelled", "Cancelled"

    class Slot(models.TextChoices):
        MORNING = "morning", "Morning (8:00 AM - 12:00 PM)"
        AFTERNOON = "afternoon", "Afternoon (1:00 PM - 5:00 PM)"

    reference = models.CharField(max_length=20, unique=True, editable=False)
    resident = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="requests"
    )
    document_type = models.ForeignKey(DocumentType, on_delete=models.PROTECT, related_name="requests")
    purpose = models.CharField(max_length=200)

    full_name = models.CharField(max_length=150)
    mobile = models.CharField(max_length=20)
    address = models.CharField(max_length=255)
    birth_date = models.DateField()
    id_file = models.FileField(upload_to="ids/%Y/%m/")

    pickup_date = models.DateField()
    pickup_slot = models.CharField(max_length=10, choices=Slot.choices)

    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    staff_remarks = models.TextField(blank=True, help_text="Shown to the resident.")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.reference} - {self.document_type.name}"

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = self._next_reference()
        super().save(*args, **kwargs)

    @classmethod
    def _next_reference(cls):
        year = timezone.localdate().year
        prefix = f"BRGY-{year}-"
        used = cls.objects.filter(reference__startswith=prefix).values_list("reference", flat=True)
        number = max((int(ref.rsplit("-", 1)[1]) for ref in used), default=0) + 1
        while cls.objects.filter(reference=f"{prefix}{number:04d}").exists():
            number += 1
        return f"{prefix}{number:04d}"

    def get_absolute_url(self):
        return reverse("documents:request_detail", args=[self.reference])

    # ---- helpers used by the templates --------------------------------------
    STEP_LABELS = ["Submitted", "Approved", "Ready for release", "Claimed"]
    _DONE_STEPS = {"pending": 1, "for_payment": 2, "ready": 3, "completed": 4}
    _ICONS = {
        "pending": "clock", "for_payment": "file", "ready": "check-circle",
        "completed": "check", "rejected": "alert", "cancelled": "x",
    }

    @property
    def status_icon(self):
        return self._ICONS.get(self.status, "info")

    @property
    def is_closed_early(self):
        return self.status in (self.Status.REJECTED, self.Status.CANCELLED)

    @property
    def can_resubmit(self):
        return self.status == self.Status.REJECTED

    @property
    def is_cancellable(self):
        return self.status == self.Status.PENDING

    @property
    def progress_steps(self):
        done = self._DONE_STEPS.get(self.status, 1)
        steps = []
        for number, label in enumerate(self.STEP_LABELS, start=1):
            state = "done" if number <= done else "current" if number == done + 1 else "todo"
            steps.append({"number": number, "label": label, "state": state})
        return steps

    @property
    def status_help(self):
        fee_text = f"₱{self.fee:,.2f}" if self.fee else None
        pay = f"Please bring {fee_text} to pay at the window." if fee_text else "There is nothing to pay."
        return {
            "pending": "Barangay staff are checking your request. We will email you when it is approved.",
            "for_payment": f"Your request is approved. Bring your QR stub on your pickup day. {pay}",
            "ready": f"Your document is ready! Show your QR stub at the Priority Window. {pay}",
            "completed": "This document has been claimed. Thank you!",
            "rejected": "Staff need something more from you. Please read their note, fix your details or ID, then send them again.",
            "cancelled": "You cancelled this request. Barangay staff may remove it from the list.",
        }[self.status]

    @property
    def id_is_image(self):
        return self.id_file.name.lower().endswith((".jpg", ".jpeg", ".png"))


class StatusLog(models.Model):
    request = models.ForeignKey(DocumentRequest, on_delete=models.CASCADE, related_name="logs")
    status = models.CharField(max_length=12, choices=DocumentRequest.Status.choices)
    note = models.CharField(max_length=255, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.request.reference}: {self.status}"
