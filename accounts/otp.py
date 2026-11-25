"""Creating, emailing and checking one-time codes (passwordless sign-in)."""
import math
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .models import EmailOTP


def _digest(email, purpose, code):
    return salted_hmac("accounts.otp", f"{email}|{purpose}|{code}").hexdigest()


def mask_email(email):
    local, _, domain = email.partition("@")
    if not domain:
        return email
    return f"{local[:1]}{'*' * max(3, len(local) - 1)}@{domain}"


def seconds_until_resend(email, purpose):
    last = EmailOTP.objects.filter(email=email, purpose=purpose).first()
    if not last:
        return 0
    elapsed = (timezone.now() - last.created_at).total_seconds()
    return max(0, math.ceil(settings.OTP_RESEND_SECONDS - elapsed))


def issue_otp(email, purpose):
    """Create a fresh code (cancelling older ones), email it, and return it."""
    EmailOTP.objects.filter(email=email, purpose=purpose, consumed=False).update(consumed=True)
    code = "".join(str(secrets.randbelow(10)) for _ in range(settings.OTP_LENGTH))
    EmailOTP.objects.create(email=email, purpose=purpose, code_hash=_digest(email, purpose, code))

    minutes = settings.OTP_TTL_SECONDS // 60
    site = settings.BARANGAY["NAME"]
    send_mail(
        subject=f"Your {site} e-Services code: {code}",
        message=(
            f"Hello!\n\n"
            f"Your 6-digit code for {site} e-Services is:\n\n"
            f"    {code}\n\n"
            f"Type this code on the website to continue. It works for {minutes} minutes.\n\n"
            f"If you did not ask for this code, you can ignore this email. "
            f"Never share this code with anyone, even if they say they are from the barangay.\n\n"
            f"- {site} e-Services"
        ),
        from_email=None,
        recipient_list=[email],
        fail_silently=False,
    )
    return code


def verify_otp(email, purpose, code):
    """Return (ok, reason). reason is one of: ok, wrong, expired, too_many."""
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    otp = EmailOTP.objects.filter(email=email, purpose=purpose, consumed=False).first()
    if otp is None:
        return False, "expired"
    if otp.is_expired:
        otp.consumed = True
        otp.save(update_fields=["consumed"])
        return False, "expired"
    if otp.attempts >= settings.OTP_MAX_ATTEMPTS:
        otp.consumed = True
        otp.save(update_fields=["consumed"])
        return False, "too_many"

    otp.attempts += 1
    if constant_time_compare(otp.code_hash, _digest(email, purpose, code)):
        otp.consumed = True
        otp.save(update_fields=["attempts", "consumed"])
        return True, "ok"
    otp.save(update_fields=["attempts"])
    return False, "wrong"
