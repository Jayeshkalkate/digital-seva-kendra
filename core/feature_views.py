"""Customer workflow views: checklists, private document locker, OCR, slots and receipt verification."""
import logging
import os
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.http import FileResponse, JsonResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import (Appointment, CustomerDocument, FormCompletionMetric,
                     RequiredDocument, Service, Application)
from .services.checklists import build_checklist
from .services.ocr import extract_document_text, suggest_fields

logger = logging.getLogger(__name__)


def document_checklist(request):
    search_query = (request.GET.get("q") or "").strip()
    services = Service.objects.filter(active=True).order_by("name")
    if search_query:
        services = services.filter(Q(name__icontains=search_query) | Q(category__icontains=search_query))
    selected_service = None
    checklist = None
    service_id = request.GET.get("service") or request.POST.get("service")
    if service_id:
        selected_service = get_object_or_404(Service, pk=service_id, active=True)
        required = RequiredDocument.objects.filter(service=selected_service).order_by("document_name")
        locker = CustomerDocument.objects.filter(user=request.user) if request.user.is_authenticated else []
        checklist = build_checklist(required, list(locker))
    return render(request, "document_checklist.html", {
        "business": _business_context(), "services": services,
        "selected_service": selected_service, "checklist": checklist, "search_query": search_query,
    })


def _business_context():
    from .utils import get_business
    return get_business()


@login_required
def document_locker(request):
    if request.method == "POST":
        title = (request.POST.get("title") or "").strip()[:180]
        category = (request.POST.get("category") or "").strip()[:80]
        upload = request.FILES.get("file")
        if not title or not upload:
            messages.error(request, "Add a document title and choose a file.")
        elif upload.size > 10 * 1024 * 1024:
            messages.error(request, "Each locker file must be 10 MB or smaller.")
        elif os.path.splitext(upload.name)[1].lower() not in {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}:
            messages.error(request, "Only PDF and common image files are supported.")
        else:
            CustomerDocument.objects.create(user=request.user, title=title, category=category, file=upload)
            messages.success(request, "Document securely added to your locker.")
            return redirect("document_locker")
    documents = CustomerDocument.objects.filter(user=request.user)
    return render(request, "document_locker.html", {"business": _business_context(), "documents": documents})


@login_required
@require_GET
def document_locker_download(request, document_id):
    document = get_object_or_404(CustomerDocument, pk=document_id, user=request.user)
    if not document.file:
        raise Http404("Document unavailable")
    filename = os.path.basename(document.file.name)
    if filename.endswith(".enc"):
        filename = filename[:-4]
    extension = os.path.splitext(filename)[1].lower()
    if extension not in {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}:
        extension = ".bin"
    safe_name = "".join(c for c in document.title if c.isalnum() or c in " -_").strip()[:70] or f"document-{document.pk}"
    return FileResponse(document.file.open("rb"), as_attachment=True, filename=f"{safe_name}{extension}")


@login_required
@require_POST
def document_locker_delete(request, document_id):
    document = get_object_or_404(CustomerDocument, pk=document_id, user=request.user)
    document.delete()
    messages.success(request, "Document removed from your locker.")
    return redirect("document_locker")


@login_required
@require_POST
def ocr_prefill(request):
    upload = request.FILES.get("document")
    if not upload:
        return JsonResponse({"ok": False, "error": "Choose a PDF or image first."}, status=400)
    try:
        text = extract_document_text(upload)
        fields = suggest_fields(text)
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    except Exception:
        logger.exception("OCR extraction failed")
        return JsonResponse({"ok": False, "error": "Could not read this document."}, status=400)
    service_id = str(request.POST.get("service_id", "")).strip()
    request.session[f"ocr_used_for_application_{service_id or 'current'}"] = True
    return JsonResponse({"ok": True, "fields": fields, "review_required": True,
                         "message": "Review every suggested value before submitting your application."})


@require_GET
def appointment_available_slots(request):
    raw_date = request.GET.get("date", "")
    try:
        selected_date = datetime.strptime(raw_date, "%Y-%m-%d").date()
    except ValueError:
        return JsonResponse({"ok": False, "error": "Provide a date in YYYY-MM-DD format."}, status=400)
    if selected_date < timezone.localdate():
        return JsonResponse({"ok": False, "error": "Choose today or a future date."}, status=400)
    booked = set(Appointment.objects.filter(
        appointment_date=selected_date, status__in=["Pending", "Confirmed"]
    ).values_list("appointment_time", flat=True))
    slots = []
    cursor = datetime.combine(selected_date, datetime.min.time()).replace(hour=9)
    end = cursor.replace(hour=17)
    while cursor <= end:
        value = cursor.time().replace(second=0, microsecond=0)
        is_past = selected_date == timezone.localdate() and value <= timezone.localtime().time().replace(second=0, microsecond=0)
        slots.append({"time": value.strftime("%H:%M"), "available": value not in booked and not is_past})
        cursor += timedelta(minutes=15)
    return JsonResponse({"ok": True, "date": raw_date, "slots": slots,
                         "available_count": sum(1 for item in slots if item["available"])})


@require_GET
def verify_receipt(request, token):
    payload = None
    # Accept old receipt QR codes while issuing all new codes under the new brand salt.
    for token_salt in ("digital-seva-receipt-verification", "digital-seva-kendra-receipt-verification"):
        try:
            payload = signing.loads(token, salt=token_salt, max_age=60 * 60 * 24 * 365 * 10)
            break
        except (signing.BadSignature, signing.SignatureExpired):
            continue
    try:
        if payload is None:
            raise signing.BadSignature("Invalid receipt token")
        application = Application.objects.select_related("service").get(
            pk=payload.get("application_id"), receipt_number=payload.get("receipt_number"), payment_status="paid"
        )
    except (signing.BadSignature, Application.DoesNotExist, AttributeError, TypeError):
        return render(request, "receipt_verification.html", {"business": _business_context(), "valid": False}, status=404)
    return render(request, "receipt_verification.html", {
        "business": _business_context(), "valid": True, "application": application,
    })


@login_required
@require_GET
def form_efficiency_report(request):
    if not (request.user.is_staff or request.user.is_superuser or getattr(request.user, "role", "") in {"admin", "superadmin"}):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    from django.db.models import Avg, Count
    metrics = FormCompletionMetric.objects.values("used_ocr").annotate(
        count=Count("id"), average_seconds=Avg("elapsed_seconds")
    ).order_by("used_ocr")
    summary = {"manual": {"count": 0, "average_seconds": None}, "ocr": {"count": 0, "average_seconds": None}}
    for row in metrics:
        key = "ocr" if row["used_ocr"] else "manual"
        summary[key] = {"count": row["count"], "average_seconds": round(row["average_seconds"] or 0, 1)}
    manual_avg = summary["manual"]["average_seconds"]
    ocr_avg = summary["ocr"]["average_seconds"]
    comparison = None
    if summary["manual"]["count"] and summary["ocr"]["count"]:
        saved_seconds = round(manual_avg - ocr_avg, 1)
        comparison = {
            "faster": saved_seconds >= 0,
            "seconds": abs(saved_seconds),
            "percent": round((abs(saved_seconds) / manual_avg) * 100, 1) if manual_avg else None,
        }
    return render(request, "form_efficiency_report.html", {
        "business": _business_context(), "summary": summary, "comparison": comparison,
    })
