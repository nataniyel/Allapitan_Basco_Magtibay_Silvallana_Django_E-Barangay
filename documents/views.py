import csv
import logging
import mimetypes
from datetime import datetime
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q, Sum
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import RequestForm, ResubmitForm, StaffUpdateForm
from .models import DocumentRequest, DocumentType, StatusLog
from .utils import REFERENCE_RE, available_pickup_dates, qr_svg

logger = logging.getLogger(__name__)
Status = DocumentRequest.Status


# ------------------------------------------------------------------ decorators
def resident_required(view):
    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.user.is_staff:
            return redirect("documents:staff_queue")
        return view(request, *args, **kwargs)
    return wrapper


def staff_required(view):
    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            messages.error(request, "That page is only for barangay staff.")
            return redirect("documents:dashboard")
        return view(request, *args, **kwargs)
    return wrapper


def _active_documents():
    return DocumentType.objects.filter(is_active=True)


def _notify(request_obj, subject, body):
    try:
        send_mail(subject, body, None, [request_obj.resident.email], fail_silently=True)
    except Exception:
        logger.exception("Could not send notification email")


# ---------------------------------------------------------------- public pages
def home(request):
    if request.user.is_authenticated:
        return redirect("documents:staff_queue" if request.user.is_staff else "documents:dashboard")
    return render(request, "documents/home.html", {
        "documents": _active_documents(),
        "sample_qr": qr_svg("BRGY-2026-0841"),
    })


def services(request):
    return render(request, "documents/services.html", {"documents": _active_documents()})


def how_it_works(request):
    return render(request, "documents/how_it_works.html")


def privacy(request):
    return render(request, "documents/privacy.html")


def track(request):
    ref = request.GET.get("ref", "").strip()
    result = None
    if ref:
        cleaned = ref.upper().replace("#", "").replace(" ", "")
        result = (DocumentRequest.objects.select_related("document_type")
                  .filter(reference=cleaned).first())
    return render(request, "documents/track.html", {"ref": ref, "result": result, "searched": bool(ref)})


# -------------------------------------------------------------------- residents
@resident_required
def dashboard(request):
    return render(request, "documents/dashboard.html", {
        "requests": request.user.requests.select_related("document_type"),
        "documents": _active_documents(),
    })


@resident_required
def request_new(request):
    if request.method == "POST":
        form = RequestForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            data = form.cleaned_data
            doc = data["document_type"]
            obj = DocumentRequest.objects.create(
                resident=request.user,
                document_type=doc,
                purpose=form.purpose_text,
                full_name=data["full_name"],
                mobile=data["mobile"],
                address=data["address"],
                birth_date=data["birth_date"],
                id_file=data["id_file"],
                pickup_date=data["pickup_date"],
                pickup_slot=data["pickup_slot"],
                fee=doc.fee,
            )
            StatusLog.objects.create(
                request=obj, status=obj.status, note="Request submitted online.", changed_by=request.user
            )
            # Remember details so next time the form is pre-filled.
            user = request.user
            user.mobile = user.mobile or data["mobile"]
            user.birth_date = user.birth_date or data["birth_date"]
            user.save(update_fields=["mobile", "birth_date"])
            _notify(obj, f"We received your request {obj.reference}",
                    f"Hello {user.first_name},\n\nWe received your request for {doc.name}.\n"
                    f"Reference number: {obj.reference}\n"
                    f"Pickup: {obj.pickup_date:%A, %B %d, %Y} ({obj.get_pickup_slot_display()})\n\n"
                    f"Please show your QR stub at the Barangay Hall Priority Window.\n"
                    f"You can check progress any time at {request.build_absolute_uri(obj.get_absolute_url())}\n")
            return redirect(f"{obj.get_absolute_url()}?new=1")
        start_step = _first_error_step(form)
    else:
        initial = {}
        slug = request.GET.get("doc")
        doc = _active_documents().filter(slug=slug).first() if slug else None
        if doc:
            initial["document_type"] = doc.pk
        form = RequestForm(user=request.user, initial=initial)
        start_step = 1

    return render(request, "documents/request_form.html", {
        "form": form,
        "documents": _active_documents(),
        "start_step": start_step,
        "slot_choices": DocumentRequest.Slot.choices,
    })


def _first_error_step(form):
    step_fields = {
        1: {"document_type", "purpose_choice", "purpose_other"},
        2: {"full_name", "mobile", "address", "birth_date", "id_file"},
    }
    for step, fields in step_fields.items():
        if fields & set(form.errors):
            return step
    return 3


@resident_required
def request_detail(request, reference):
    obj = get_object_or_404(
        DocumentRequest.objects.select_related("document_type"),
        reference=reference, resident=request.user,
    )
    staff_url = request.build_absolute_uri(reverse("documents:staff_detail", args=[obj.reference]))
    return render(request, "documents/request_detail.html", {
        "r": obj,
        "qr": qr_svg(staff_url),
        "just_submitted": request.GET.get("new") == "1",
        "logs": obj.logs.all(),
    })


@resident_required
@require_POST
def request_cancel(request, reference):
    obj = get_object_or_404(DocumentRequest, reference=reference, resident=request.user)
    if obj.is_cancellable:
        obj.status = Status.CANCELLED
        obj.save(update_fields=["status", "updated_at"])
        StatusLog.objects.create(request=obj, status=obj.status, note="Cancelled by resident.",
                                 changed_by=request.user)
        messages.success(request, f"Request {obj.reference} was cancelled.")
    else:
        messages.error(request, "This request can no longer be cancelled. Please visit the Barangay Hall.")
    return redirect(obj.get_absolute_url())


@resident_required
def request_resubmit(request, reference):
    obj = get_object_or_404(
        DocumentRequest.objects.select_related("document_type"),
        reference=reference, resident=request.user,
    )
    if not obj.can_resubmit:
        messages.info(request, "This request does not need any changes right now.")
        return redirect(obj.get_absolute_url())

    if request.method == "POST":
        form = ResubmitForm(request.POST, request.FILES)
        if form.is_valid():
            data = form.cleaned_data
            obj.full_name, obj.mobile = data["full_name"], data["mobile"]
            obj.address, obj.birth_date = data["address"], data["birth_date"]
            obj.id_file = data["id_file"]
            obj.status = Status.PENDING
            obj.staff_remarks = ""  # the old note stays in the history below
            moved = False
            if obj.pickup_date <= timezone.localdate():  # the old pickup day has passed
                options = [o for o in available_pickup_dates()
                           if o["n"] >= obj.document_type.processing_days]
                if options:
                    obj.pickup_date, moved = options[0]["date"], True
            obj.save()
            note = "Resident sent updated details and ID."
            if data["message"].strip():
                note += " " + data["message"].strip()
            StatusLog.objects.create(request=obj, status=obj.status, note=note[:255], changed_by=request.user)
            extra = f" Your pickup day was moved to {obj.pickup_date:%A, %B %d}." if moved else ""
            messages.success(request, "Thank you! Your updated details were sent to the barangay for review." + extra)
            return redirect(obj.get_absolute_url())
    else:
        form = ResubmitForm(initial={
            "full_name": obj.full_name, "mobile": obj.mobile,
            "address": obj.address, "birth_date": obj.birth_date,
        })
    return render(request, "documents/request_resubmit.html", {"form": form, "r": obj})


# ------------------------------------------------------------------------ staff
@staff_required
def staff_queue(request):
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    qs = DocumentRequest.objects.select_related("document_type", "resident")

    if query:
        match = REFERENCE_RE.search(query.upper())  # works with a scanned QR link too
        if match:
            qs = qs.filter(reference=match.group(0))
        else:
            qs = qs.filter(
                Q(reference__icontains=query) | Q(full_name__icontains=query)
                | Q(resident__email__icontains=query) | Q(document_type__name__icontains=query)
            )
    if status == Status.COMPLETED:
        return redirect("documents:staff_records")
    if not query:
        qs = qs.exclude(status=Status.COMPLETED)  # finished work lives in "Completed records"
    if status in Status.values:
        qs = qs.filter(status=status)

    counts = {row["status"]: row["n"] for row in
              DocumentRequest.objects.values("status").annotate(n=Count("id"))}
    active_total = sum(n for key, n in counts.items() if key != Status.COMPLETED)
    tabs = [{"value": "", "label": "All active", "count": active_total}]
    for value, label in Status.choices:
        if value != Status.COMPLETED:
            tabs.append({"value": value, "label": label, "count": counts.get(value, 0)})

    page = Paginator(qs, 15).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "staff/queue.html", {
        "page": page, "q": query, "status": status, "tabs": tabs, "querystring": params.urlencode(),
        "completed_total": counts.get(Status.COMPLETED, 0),
    })


@staff_required
def staff_detail(request, reference):
    obj = get_object_or_404(
        DocumentRequest.objects.select_related("document_type", "resident"), reference=reference
    )
    if request.method == "POST":
        form = StaffUpdateForm(request.POST)
        if form.is_valid():
            new_status = form.cleaned_data["status"]
            remarks = form.cleaned_data["staff_remarks"].strip()
            status_changed = new_status != obj.status
            if status_changed or remarks != obj.staff_remarks:
                obj.status, obj.staff_remarks = new_status, remarks
                obj.save(update_fields=["status", "staff_remarks", "updated_at"])
                StatusLog.objects.create(
                    request=obj, status=new_status, note=remarks[:255], changed_by=request.user
                )
                if status_changed:
                    _notify(obj, f"Update on your request {obj.reference}",
                            f"Hello {obj.resident.first_name},\n\n"
                            f"Your request for {obj.document_type.name} is now: {obj.get_status_display()}.\n\n"
                            f"{obj.status_help}\n"
                            + (f"\nNote from the barangay: {remarks}\n" if remarks else ""))
                messages.success(request, "Saved. The resident has been emailed about the new status."
                                 if status_changed else "Note saved.")
            else:
                messages.info(request, "Nothing was changed.")
            return redirect("documents:staff_detail", reference=obj.reference)
    else:
        form = StaffUpdateForm(initial={"status": obj.status, "staff_remarks": obj.staff_remarks})
    return render(request, "staff/detail.html", {"r": obj, "form": form, "logs": obj.logs.select_related("changed_by")})


@staff_required
@require_POST
def staff_remove(request, reference):
    """Permanently remove a request that the resident cancelled."""
    obj = get_object_or_404(DocumentRequest, reference=reference)
    if obj.status != Status.CANCELLED:
        messages.error(request, "Only cancelled requests can be removed.")
        return redirect("documents:staff_detail", reference=obj.reference)
    ref = obj.reference
    if obj.id_file:
        obj.id_file.delete(save=False)  # also delete the uploaded ID from storage
    obj.delete()
    messages.success(request, f"Request {ref} was removed.")
    return redirect("documents:staff_queue")


@staff_required
def staff_id_file(request, reference):
    obj = get_object_or_404(DocumentRequest, reference=reference)
    if not obj.id_file:
        raise Http404
    content_type = mimetypes.guess_type(obj.id_file.name)[0] or "application/octet-stream"
    response = FileResponse(obj.id_file.open("rb"), content_type=content_type)
    response["Content-Disposition"] = "inline"
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response


def _csv_safe(value):
    """Stop spreadsheet programs from running a cell that starts like a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@staff_required
def staff_records(request):
    """Archive of completed documents, with filters and a CSV download."""
    query = request.GET.get("q", "").strip()
    doc_slug = request.GET.get("doc", "")
    month = request.GET.get("month", "")

    done = (DocumentRequest.objects.filter(status=Status.COMPLETED)
            .select_related("document_type")
            .annotate(completed_on=Max("logs__created_at", filter=Q(logs__status=Status.COMPLETED))))
    qs = done
    if query:
        match = REFERENCE_RE.search(query.upper())
        if match:
            qs = qs.filter(reference=match.group(0))
        else:
            qs = qs.filter(Q(reference__icontains=query) | Q(full_name__icontains=query)
                           | Q(address__icontains=query) | Q(purpose__icontains=query))
    if doc_slug:
        qs = qs.filter(document_type__slug=doc_slug)
    if month:
        try:
            start = timezone.make_aware(datetime.strptime(month, "%Y-%m"))
            end = timezone.make_aware(datetime(start.year + (start.month == 12), start.month % 12 + 1, 1))
            qs = qs.filter(completed_on__gte=start, completed_on__lt=end)
        except ValueError:
            month = ""
    qs = qs.order_by("-completed_on", "-id")

    if request.GET.get("export") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="completed-records-{timezone.localdate():%Y-%m-%d}.csv"')
        response.write("\ufeff")  # lets Excel read the file correctly
        writer = csv.writer(response)
        writer.writerow(["Reference", "Document", "Name", "Address", "Purpose",
                         "Fee (PHP)", "Pickup date", "Completed on"])
        for r in qs:
            writer.writerow([_csv_safe(v) for v in (
                r.reference, r.document_type.name, r.full_name, r.address, r.purpose, r.fee,
                r.pickup_date.isoformat(),
                timezone.localtime(r.completed_on).strftime("%Y-%m-%d %H:%M") if r.completed_on else "",
            )])
        return response

    today = timezone.localdate()
    month_start = timezone.make_aware(datetime(today.year, today.month, 1))
    stats = {
        "total": done.count(),
        "this_month": done.filter(completed_on__gte=month_start).count(),
        "shown": qs.count(),
        "fees": qs.aggregate(total=Sum("fee"))["total"] or 0,
    }
    by_type = (DocumentRequest.objects.filter(status=Status.COMPLETED)
               .values("document_type__name").annotate(n=Count("id")).order_by("-n"))

    months, year, mon = [], today.year, today.month
    for _ in range(12):
        months.append({"value": f"{year}-{mon:02d}", "label": datetime(year, mon, 1).strftime("%B %Y")})
        mon -= 1
        if mon == 0:
            year, mon = year - 1, 12

    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    params.pop("export", None)
    return render(request, "staff/records.html", {
        "page": page, "q": query, "doc_slug": doc_slug, "month": month, "months": months,
        "documents": DocumentType.objects.all(), "stats": stats, "by_type": by_type,
        "querystring": params.urlencode(),
    })
