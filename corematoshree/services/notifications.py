"""SMS/WhatsApp delivery helpers. Providers remain optional and are enabled by env vars."""
import logging
import re
from urllib.parse import urljoin

import requests
from django.conf import settings
from django.db import IntegrityError

from corematoshree.models import NotificationDispatchLog

logger = logging.getLogger(__name__)


def normalize_indian_phone(value):
    """Normalize common Indian mobile formats to E.164; preserve explicit country codes."""
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 10:
        return "+91" + digits
    if len(digits) == 12 and digits.startswith("91"):
        return "+" + digits
    if 11 <= len(digits) <= 15:
        return "+" + digits
    return ""


def _send_twilio(phone, body, whatsapp=False):
    sid = getattr(settings, "TWILIO_ACCOUNT_SID", "")
    token = getattr(settings, "TWILIO_AUTH_TOKEN", "")
    sender = getattr(settings, "TWILIO_WHATSAPP_FROM" if whatsapp else "TWILIO_SMS_FROM", "")
    if not (sid and token and sender):
        return None
    recipient = f"whatsapp:{phone}" if whatsapp else phone
    sender = sender if sender.startswith("whatsapp:") or not whatsapp else f"whatsapp:{sender}"
    response = requests.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        data={"From": sender, "To": recipient, "Body": body},
        auth=(sid, token), timeout=15,
    )
    response.raise_for_status()
    payload = response.json()
    return payload.get("sid", "")


def _send_fast2sms(phone, body):
    api_key = getattr(settings, "FAST2SMS_API_KEY", "")
    if not api_key:
        return None
    digits = phone.lstrip("+")
    response = requests.post(
        "https://www.fast2sms.com/dev/bulkV2",
        headers={"authorization": api_key, "Content-Type": "application/json"},
        json={"route": "q", "message": body[:900], "language": "english", "flash": 0, "numbers": digits[-10:]},
        timeout=15,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("return") is False:
        raise RuntimeError(payload.get("message", "Fast2SMS rejected the message"))
    return str(payload.get("request_id", ""))


def send_customer_message(phone, body, *, idempotency_key, prefer_whatsapp=False):
    """Send via configured WhatsApp/SMS provider and persist idempotent delivery status.

    This intentionally never falls back to a fake successful delivery. If provider credentials
    are absent, a pending/failed log is written and the caller can still continue the workflow.
    """
    normalized = normalize_indian_phone(phone)
    if not normalized:
        return False
    try:
        log, created = NotificationDispatchLog.objects.get_or_create(
            key=idempotency_key,
            defaults={"status": "pending"},
        )
    except IntegrityError:
        log = NotificationDispatchLog.objects.get(key=idempotency_key)
        created = False
    if not created and log.status == "sent":
        return True

    try:
        message_id = None
        if prefer_whatsapp and getattr(settings, "TWILIO_WHATSAPP_FROM", ""):
            message_id = _send_twilio(normalized, body, whatsapp=True)
            channel = "whatsapp"
        elif getattr(settings, "FAST2SMS_API_KEY", ""):
            message_id = _send_fast2sms(normalized, body)
            channel = "sms"
        else:
            message_id = _send_twilio(normalized, body, whatsapp=False)
            channel = "sms"
        if message_id is None:
            log.status = "not_configured"
            log.error = "No SMS/WhatsApp provider credentials configured."
            log.save(update_fields=["status", "error"])
            return False
        log.channel = channel
        log.status = "sent"
        log.provider_message_id = str(message_id)
        log.error = ""
        log.save(update_fields=["channel", "status", "provider_message_id", "error"])
        return True
    except Exception as exc:  # noqa: BLE001 - do not break the underlying application flow
        logger.exception("Customer notification delivery failed")
        log.status = "failed"
        log.error = str(exc)[:2000]
        log.save(update_fields=["status", "error"])
        return False


def notify_application_status(application, old_status, new_status):
    if not getattr(application, "notification_consent", False):
        return False
    body = (
        f"Matoshree Cyber: application {application.application_number} for {application.service.name} "
        f"changed from {old_status or 'submitted'} to {new_status}. "
        f"Track: {getattr(settings, 'BASE_URL', '').rstrip('/')}/track-application/"
    )
    return send_customer_message(
        application.phone, body,
        idempotency_key=f"app-status:{application.pk}:{new_status}:{application.updated_at.isoformat()}",
        prefer_whatsapp=getattr(settings, "NOTIFICATION_CHANNEL", "sms").lower() == "whatsapp",
    )



def notify_appointment_update(appointment, previous_status=None, *, event="updated"):
    """Notify an opted-in customer when an appointment is booked or changed.

    The model's auto-updated timestamp makes the dispatch key unique per saved edit,
    while still preventing the scheduled job from repeating the same notification.
    """
    if not getattr(appointment, "notification_consent", False):
        return False
    if event == "booked":
        lead = "Your appointment request has been received."
    else:
        lead = "Your appointment details have been updated."
        if previous_status and previous_status != appointment.status:
            lead = f"Your appointment status changed from {previous_status} to {appointment.status}."
    body = (
        f"Matoshree Cyber: {lead} Service: {appointment.service.name}. "
        f"Date: {appointment.appointment_date:%d %b %Y}; "
        f"Time: {appointment.appointment_time:%I:%M %p}. Status: {appointment.status}."
    )
    return send_customer_message(
        appointment.phone, body,
        idempotency_key=f"appointment-update:{appointment.pk}:{appointment.updated_at.isoformat()}",
        prefer_whatsapp=getattr(settings, "NOTIFICATION_CHANNEL", "sms").lower() == "whatsapp",
    )
