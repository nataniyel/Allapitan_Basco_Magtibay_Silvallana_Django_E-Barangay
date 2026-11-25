from django import forms

from .models import User

ROLE_CHOICES = [("resident", "I'm a resident"), ("staff", "I'm barangay staff")]


class RegisterForm(forms.Form):
    full_name = forms.CharField(
        label="Full name",
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "name", "placeholder": "e.g. Juan Dela Cruz"}),
    )
    address = forms.CharField(
        label="Home address (Purok / Street)",
        max_length=255,
        widget=forms.TextInput(
            attrs={"autocomplete": "street-address", "placeholder": "e.g. Block 4 Lot 12, Purok 2"}
        ),
    )
    email = forms.EmailField(
        label="Email address",
        help_text="We will send a 6-digit code to this email. No password is needed.",
        widget=forms.EmailInput(
            attrs={"autocomplete": "email", "inputmode": "email", "placeholder": "name@email.com"}
        ),
    )
    consent = forms.BooleanField(
        label="I agree that the barangay may use my details to process my document requests.",
        error_messages={"required": "Please tick this box so we can continue."},
    )

    def clean_full_name(self):
        return " ".join(self.cleaned_data["full_name"].split())

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "This email already has an account. Please use “Sign In” instead."
            )
        return email


class LoginForm(forms.Form):
    role = forms.ChoiceField(choices=ROLE_CHOICES, initial="resident", widget=forms.RadioSelect)
    email = forms.EmailField(
        label="Email address",
        widget=forms.EmailInput(
            attrs={"autocomplete": "email", "inputmode": "email", "placeholder": "name@email.com"}
        ),
    )

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class OTPForm(forms.Form):
    code = forms.CharField(
        label="6-digit code",
        max_length=12,
        error_messages={"required": "Please type the 6-digit code from your email."},
        widget=forms.TextInput(
            attrs={
                "inputmode": "numeric",
                "autocomplete": "one-time-code",
                "maxlength": "6",
                "pattern": "[0-9]*",
                "placeholder": "000000",
                "class": "otp-input",
                "autofocus": "autofocus",
            }
        ),
    )
