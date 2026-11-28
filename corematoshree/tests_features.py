from datetime import time, timedelta
from types import SimpleNamespace
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Appointment, NotificationDispatchLog, Service
from .services.checklists import build_checklist, document_matches, normalize_document_name
from .services.notifications import normalize_indian_phone, notify_appointment_update
from .services.ocr import suggest_fields


class DocumentWorkflowUnitTests(TestCase):
    def test_document_alias_matching(self):
        self.assertTrue(document_matches("Aadhaar Card", "Aadhar copy"))
        self.assertTrue(document_matches("PAN Card", "PAN"))
        self.assertFalse(document_matches("Passport", "School Leaving Certificate"))

    def test_document_name_normalization(self):
        self.assertEqual(normalize_document_name("Aadhaar Card - Front Copy"), "aadhaarcard")

    def test_checklist_lists_documents_missing_from_locker(self):
        required = [SimpleNamespace(document_name="Aadhaar Card"), SimpleNamespace(document_name="PAN Card")]
        locker = [SimpleNamespace(title="Aadhar copy", category="Identity")]
        result = build_checklist(required, locker)
        self.assertEqual(result["missing"], ["PAN Card"])
        self.assertTrue(result["items"][0]["available"])
        self.assertFalse(result["items"][1]["available"])

    def test_ocr_suggests_reviewable_contact_fields(self):
        fields = suggest_fields("Name: Jayesh Kalkate\nMobile: 9876543210\nEmail: jayesh@example.com\nAddress: Pune")
        self.assertEqual(fields["full_name"], "Jayesh Kalkate")
        self.assertEqual(fields["phone"], "9876543210")
        self.assertEqual(fields["email"], "jayesh@example.com")
        self.assertEqual(fields["address"], "Pune")

    def test_phone_normalization_for_india(self):
        self.assertEqual(normalize_indian_phone("98765 43210"), "+919876543210")
        self.assertEqual(normalize_indian_phone("+91-9876543210"), "+919876543210")
        self.assertEqual(normalize_indian_phone("123"), "")


class AppointmentSlotApiTests(TestCase):
    def setUp(self):
        self.service = Service.objects.create(name="PAN Card", category="Government", active=True)
        self.day = timezone.localdate() + timedelta(days=3)
        Appointment.objects.create(
            full_name="Booked Customer", phone="9876543210", email="customer@example.com",
            service=self.service, appointment_date=self.day, appointment_time=time(9, 0), status="Confirmed",
        )

    def test_api_returns_booked_and_available_slots(self):
        response = self.client.get(reverse("appointment_available_slots"), {"date": self.day.isoformat()})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["slots"][0]["available"])
        self.assertTrue(payload["slots"][1]["available"])

    def test_api_rejects_bad_date(self):
        response = self.client.get(reverse("appointment_available_slots"), {"date": "tomorrow"})
        self.assertEqual(response.status_code, 400)
    def test_form_rejects_times_outside_15_minute_grid(self):
        from .forms import AppointmentForm
        form = AppointmentForm({
            "full_name": "Test Customer", "phone": "9876543210",
            "email": "customer@example.com", "service": self.service.pk,
            "appointment_date": self.day.isoformat(), "appointment_time": "09:05",
            "message": "",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("15-minute", str(form.errors))


    @override_settings(FAST2SMS_API_KEY="")
    def test_appointment_notification_is_recorded_without_faking_delivery(self):
        appointment = Appointment.objects.create(
            full_name="Test Customer", phone="9876543210", email="customer@example.com",
            service=self.service, appointment_date=self.day, appointment_time=time(10, 0),
            status="Pending", notification_consent=True,
        )
        sent = notify_appointment_update(appointment, event="booked")
        self.assertFalse(sent)
        dispatch = NotificationDispatchLog.objects.get(
            key=f"appointment-update:{appointment.pk}:{appointment.updated_at.isoformat()}"
        )
        self.assertEqual(dispatch.status, "not_configured")

    @override_settings(FAST2SMS_API_KEY="test-fast2sms-key")
    def test_opted_in_appointment_notification_uses_fast2sms_only(self):
        from unittest.mock import Mock, patch
        appointment = Appointment.objects.create(
            full_name="SMS Customer", phone="9876543210", email="customer@example.com",
            service=self.service, appointment_date=self.day, appointment_time=time(10, 30),
            status="Pending", notification_consent=True,
        )
        response = Mock()
        response.json.return_value = {"return": True, "request_id": "fast2sms-test-123"}
        response.raise_for_status.return_value = None
        with patch("corematoshree.services.notifications.requests.post", return_value=response) as post:
            sent = notify_appointment_update(appointment, event="booked")

        self.assertTrue(sent)
        post.assert_called_once()
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://www.fast2sms.com/dev/bulkV2")
        self.assertEqual(kwargs["headers"]["authorization"], "test-fast2sms-key")
        self.assertEqual(kwargs["json"]["route"], "q")
        self.assertEqual(kwargs["json"]["numbers"], "9876543210")
        dispatch = NotificationDispatchLog.objects.get(
            key=f"appointment-update:{appointment.pk}:{appointment.updated_at.isoformat()}"
        )
        self.assertEqual(dispatch.channel, "sms")
        self.assertEqual(dispatch.status, "sent")

    def test_appointment_notifications_are_skipped_without_opt_in(self):
        appointment = Appointment.objects.create(
            full_name="No Consent", phone="9876543210", email="customer@example.com",
            service=self.service, appointment_date=self.day, appointment_time=time(10, 15),
            status="Pending", notification_consent=False,
        )
        self.assertFalse(notify_appointment_update(appointment, event="booked"))
        self.assertFalse(NotificationDispatchLog.objects.filter(key__startswith=f"appointment-update:{appointment.pk}:").exists())

    def test_invalid_receipt_token_is_not_verified(self):
        response = self.client.get(reverse("verify_receipt", kwargs={"token": "not-a-valid-signature"}))
        self.assertEqual(response.status_code, 404)
