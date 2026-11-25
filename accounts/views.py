import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import LoginForm, OTPForm, RegisterForm
from .models import EmailOTP, User
from .otp import issue_otp, mask_email, seconds_until_resend, verify_otp

logger = logging.getLogger(__name__)
PENDING = "pending_auth"


def _home_for(user):
    return "documents:staff_queue" if user.is_staff else "documents:dashboard"


def _safe_next(request):
    target = request.GET.get("next") or request.POST.get("next") or ""
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return target
    return ""


def _send_code(request, email, purpose):
    try:
        code = issue_otp(email, purpose)
    except Exception:  # mail server down, bad address, etc.
        logger.exception("Could not send OTP email")
        messages.error(
            request,
            "We could not send the email right now. Please check the address and try again, "
            "or visit the Barangay Hall for help.",
        )
        return False
    if settings.DEMO_SHOW_OTP:
        request.session["demo_code"] = code
    return True


def register_view(request):
    if request.user.is_authenticated:
        return redirect(_home_for(request.user))
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        if _send_code(request, data["email"], EmailOTP.SIGNUP):
            request.session[PENDING] = {
                "email": data["email"],
                "purpose": EmailOTP.SIGNUP,
                "role": "resident",
                "full_name": data["full_name"],
                "address": data["address"],
                "next": _safe_next(request),
            }
            return redirect("accounts:verify")
    return render(request, "accounts/register.html", {"form": form, "next": _safe_next(request)})


def login_view(request):
    if request.user.is_authenticated:
        return redirect(_home_for(request.user))
    role = request.GET.get("as", "resident")
    form = LoginForm(request.POST or None, initial={"role": role if role in ("resident", "staff") else "resident"})
    no_account = False
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        chosen = form.cleaned_data["role"]
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if chosen == "staff":
            if not user or not user.is_staff:
                form.add_error("email", "This email is not registered as barangay staff. "
                                        "Please check the address or ask your administrator.")
        elif not user:
            no_account = True
            form.add_error("email", "We could not find an account with this email.")
        elif user.is_staff:
            form.add_error("email", "This email belongs to barangay staff. "
                                    "Please choose “I'm barangay staff” above.")
        if not form.errors and _send_code(request, email, EmailOTP.LOGIN):
            request.session[PENDING] = {
                "email": email, "purpose": EmailOTP.LOGIN, "role": chosen, "next": _safe_next(request),
            }
            return redirect("accounts:verify")
    return render(request, "accounts/login.html",
                  {"form": form, "no_account": no_account, "next": _safe_next(request)})


def verify_view(request):
    pending = request.session.get(PENDING)
    if not pending:
        messages.info(request, "Please enter your email first so we can send you a code.")
        return redirect("accounts:login")

    email, purpose = pending["email"], pending["purpose"]
    form = OTPForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        ok, reason = verify_otp(email, purpose, form.cleaned_data["code"])
        if ok:
            user = _finish_sign_in(request, pending)
            if user:
                destination = pending.get("next") or ""
                request.session.pop(PENDING, None)
                request.session.pop("demo_code", None)
                messages.success(request, f"Welcome, {user.first_name}! You are now signed in.")
                if destination and not user.is_staff:
                    return redirect(destination)
                return redirect(_home_for(user))
            request.session.pop(PENDING, None)
            return redirect("accounts:login")
        form.add_error("code", {
            "wrong": "That code does not match. Please check your email and try again.",
            "expired": "That code has expired. Please tap “Send a new code” below.",
            "too_many": "Too many wrong tries. Please tap “Send a new code” below.",
        }[reason])

    context = {
        "form": form,
        "masked_email": mask_email(email),
        "purpose": purpose,
        "resend_wait": seconds_until_resend(email, purpose),
        "ttl_minutes": settings.OTP_TTL_SECONDS // 60,
        "demo_code": request.session.get("demo_code") if settings.DEMO_SHOW_OTP else None,
    }
    return render(request, "accounts/verify.html", context)


def _finish_sign_in(request, pending):
    email = pending["email"]
    if pending["purpose"] == EmailOTP.SIGNUP:
        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                "full_name": pending.get("full_name", ""),
                "address": pending.get("address", ""),
                "email_verified": True,
            },
        )
    else:
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user is None or (pending.get("role") == "staff" and not user.is_staff):
            messages.error(request, "Sorry, we could not sign you in with that email.")
            return None
    if not user.email_verified:
        user.email_verified = True
        user.save(update_fields=["email_verified"])
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return user


@require_POST
def resend_view(request):
    pending = request.session.get(PENDING)
    if not pending:
        return redirect("accounts:login")
    wait = seconds_until_resend(pending["email"], pending["purpose"])
    if wait > 0:
        messages.warning(request, f"Please wait {wait} more seconds before asking for a new code.")
    elif _send_code(request, pending["email"], pending["purpose"]):
        messages.success(request, "A new code is on its way. Please check your email.")
    return redirect("accounts:verify")


def change_email_view(request):
    pending = request.session.pop(PENDING, None) or {}
    request.session.pop("demo_code", None)
    return redirect("accounts:register" if pending.get("purpose") == EmailOTP.SIGNUP else "accounts:login")


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You have been signed out. See you again soon!")
    return redirect("documents:home")
