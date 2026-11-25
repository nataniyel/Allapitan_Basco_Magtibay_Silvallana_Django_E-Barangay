import re
from datetime import date

from django import forms
from django.conf import settings

from .models import DocumentRequest, DocumentType
from .utils import available_pickup_dates

PURPOSES = [
    ("", "Choose a reason..."),
    ("Local employment", "Local employment"),
    ("Postal ID / National ID / Passport", "Postal ID / National ID / Passport"),
    ("School or scholarship", "School or scholarship"),
    ("Medical or financial assistance", "Medical or financial assistance"),
    ("Business permit", "Business permit"),
    ("Legal or court requirement", "Legal or court requirement"),
    ("Bank or loan", "Bank or loan"),
    ("other", "Other (please tell us)"),
]
ALLOWED_ID_EXTENSIONS = (".jpg", ".jpeg", ".png", ".pdf")
MOBILE_RE = re.compile(r"^(09\d{9}|\+639\d{9})$")


class RequestForm(forms.Form):
    # Step 1
    document_type = forms.ModelChoiceField(
        queryset=DocumentType.objects.filter(is_active=True),
        empty_label=None,
        error_messages={"required": "Please choose the document you need."},
    )
    purpose_choice = forms.ChoiceField(
        choices=PURPOSES, label="What do you need it for?",
        error_messages={"required": "Please choose a reason."},
    )
    purpose_other = forms.CharField(
        required=False, max_length=150, label="Please tell us the reason",
        widget=forms.TextInput(attrs={"placeholder": "Type the reason here"}),
    )
    # Step 2
    full_name = forms.CharField(
        label="Full name", max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    mobile = forms.CharField(
        label="Mobile number", max_length=20,
        help_text="Example: 0917 555 0192",
        widget=forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel", "placeholder": "09XX XXX XXXX"}),
    )
    address = forms.CharField(
        label="Complete address (Purok / Street)", max_length=255,
        widget=forms.TextInput(attrs={"autocomplete": "street-address"}),
    )
    birth_date = forms.DateField(
        label="Date of birth",
        widget=forms.SelectDateWidget(
            years=range(date.today().year - 10, date.today().year - 111, -1),
            empty_label=("Year", "Month", "Day"),
        ),
        error_messages={"required": "Please choose your date of birth.", "invalid": "Please check the date of birth."},
    )
    id_file = forms.FileField(
        label="Photo or scan of your valid ID",
        help_text="JPG, PNG or PDF, up to %d MB." % settings.MAX_ID_UPLOAD_MB,
        widget=forms.ClearableFileInput(attrs={"accept": ".jpg,.jpeg,.png,.pdf,image/*"}),
        error_messages={"required": "Please attach a photo or scan of your ID."},
    )
    # Step 3
    pickup_date = forms.ChoiceField(
        choices=[], error_messages={"required": "Please choose a pickup day."},
    )
    pickup_slot = forms.ChoiceField(
        choices=DocumentRequest.Slot.choices, initial=DocumentRequest.Slot.MORNING,
        widget=forms.RadioSelect,
        error_messages={"required": "Please choose morning or afternoon."},
    )
    confirm = forms.BooleanField(
        label="I confirm that the information I gave is true and correct.",
        error_messages={"required": "Please tick this box to submit your request."},
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.date_options = available_pickup_dates()
        self.fields["pickup_date"].choices = [(o["date"].isoformat(), o["date"].isoformat()) for o in self.date_options]
        if user is not None:
            self.fields["full_name"].initial = user.full_name
            self.fields["address"].initial = user.address
            self.fields["mobile"].initial = user.mobile
            if user.birth_date:
                self.fields["birth_date"].initial = user.birth_date

    # ---- validation -----------------------------------------------------------
    def clean_full_name(self):
        return " ".join(self.cleaned_data["full_name"].split())

    def clean_mobile(self):
        raw = re.sub(r"[\s\-()]", "", self.cleaned_data["mobile"])
        if not MOBILE_RE.match(raw):
            raise forms.ValidationError("Please enter a Philippine mobile number, like 0917 555 0192.")
        return raw

    def clean_pickup_date(self):
        return date.fromisoformat(self.cleaned_data["pickup_date"])

    def clean_id_file(self):
        upload = self.cleaned_data["id_file"]
        if not upload.name.lower().endswith(ALLOWED_ID_EXTENSIONS):
            raise forms.ValidationError("Please upload a JPG, PNG or PDF file.")
        if upload.size > settings.MAX_ID_UPLOAD_MB * 1024 * 1024:
            raise forms.ValidationError(f"The file is too big. Please keep it under {settings.MAX_ID_UPLOAD_MB} MB.")
        return upload

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("purpose_choice") == "other" and not (cleaned.get("purpose_other") or "").strip():
            self.add_error("purpose_other", "Please tell us the reason.")
        doc, chosen = cleaned.get("document_type"), cleaned.get("pickup_date")
        if doc and chosen:
            option = next((o for o in self.date_options if o["date"] == chosen), None)
            if option and option["n"] < doc.processing_days:
                self.add_error(
                    "pickup_date",
                    f"{doc.name} needs about {doc.processing_days} working days. Please pick a later day.",
                )
        return cleaned

    @property
    def purpose_text(self):
        data = self.cleaned_data
        if data["purpose_choice"] == "other":
            return data["purpose_other"].strip()
        return data["purpose_choice"]


class StaffUpdateForm(forms.Form):
    status = forms.ChoiceField(choices=DocumentRequest.Status.choices, widget=forms.RadioSelect)
    staff_remarks = forms.CharField(
        required=False, label="Note to the resident (optional)",
        help_text="The resident can read this note. For a rejected request, please explain what is needed.",
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class ResubmitForm(forms.Form):
    """Lets a resident fix details / re-upload an ID after staff asked for changes."""

    full_name = RequestForm.base_fields["full_name"]
    mobile = RequestForm.base_fields["mobile"]
    address = RequestForm.base_fields["address"]
    birth_date = RequestForm.base_fields["birth_date"]
    id_file = forms.FileField(
        label="New photo or scan of your valid ID",
        help_text="JPG, PNG or PDF, up to %d MB." % settings.MAX_ID_UPLOAD_MB,
        widget=forms.ClearableFileInput(attrs={"accept": ".jpg,.jpeg,.png,.pdf,image/*"}),
        error_messages={"required": "Please attach a new photo or scan of your ID."},
    )
    message = forms.CharField(
        required=False, max_length=200, label="Message to the barangay staff (optional)",
        help_text="For example: “I attached a clearer photo of my ID.”",
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    clean_full_name = RequestForm.clean_full_name
    clean_mobile = RequestForm.clean_mobile
    clean_id_file = RequestForm.clean_id_file
