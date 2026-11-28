"""Customer SMS notifications delivered through Fast2SMS only.

WhatsApp remains available as a user-initiated contact link on public pages; the
application does not send automated WhatsApp messages or depend on Twilio.
"""
import logging
import re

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


def _send_fast2sms(phone, body):
    """Send one SMS through Fast2SMS Quick SMS API (route=q)."""
    api_key = getattr(settings, "FAST2SMS_API_KEY", "")
    if not api_key:
        return None

    digits = phone.lstrip("+")
    response = requests.post(
        "https://www.fast2sms.com/dev/bulkV2",
        headers={"authorization": api_key, "Content-Type": "application/json"},
        json={
            "route": "q",
            "message": body[:900],
            "language": "english",
            "flash": 0,
            "numbers": digits[-10:],
        },
        timeout=15,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("return") is False:
        raise RuntimeError(payload.get("message", "Fast2SMS rejected the message"))
    return str(payload.get("request_id", ""))


def send_customer_message(phone, body, *, idempotency_key):
    """Send an opted-in customer SMS via Fast2SMS and persist its delivery attempt.

    No Twilio or WhatsApp API fallback is used. If Fast2SMS is not configured,
    the dispatch is marked not_configured rather than pretending it was sent.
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
        message_id = _send_fast2sms(normalized, body)
        if message_id is None:
            log.status = "not_configured"
            log.channel = "sms"
            log.error = "FAST2SMS_API_KEY is not configured."
            log.save(update_fields=["status", "channel", "error"])
            return False

        log.channel = "sms"
        log.status = "sent"
        log.provider_message_id = str(message_id)
        log.error = ""
        log.save(update_fields=["channel", "status", "provider_message_id", "error"])
        return True
    except Exception as exc:  # noqa: BLE001 - notification failure must not break customer workflows
        logger.exception("Fast2SMS customer notification failed")
        log.channel = "sms"
        log.status = "failed"
        log.error = str(exc)[:2000]
        log.save(update_fields=["channel", "status", "error"])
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
        application.phone,
        body,
        idempotency_key=f"app-status:{application.pk}:{new_status}:{application.updated_at.isoformat()}",
    )


def notify_appointment_update(appointment, previous_status=None, *, event="updated"):
    """Send an SMS to an opted-in customer when an appointment is booked or changed."""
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
        appointment.phone,
        body,
        idempotency_key=f"appointment-update:{appointment.pk}:{appointment.updated_at.isoformat()}",
    )
