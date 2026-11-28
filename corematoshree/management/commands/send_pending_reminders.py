from datetime import timedelta
from django.core.management.base import BaseCommand
from django.conf import settings
from django.utils import timezone
from corematoshree.models import Application, Appointment
from corematoshree.services.notifications import send_customer_message


class Command(BaseCommand):
    help = "Send idempotent SMS/WhatsApp reminders for pending applications and tomorrow's appointments."

    def handle(self, *args, **options):
        today = timezone.localdate()
        stale_before = timezone.now() - timedelta(days=3)
        pending = Application.objects.filter(
            status__in=["pending", "review"], notification_consent=True, created_at__lte=stale_before
        ).select_related("service")
        app_count = 0
        for application in pending.iterator():
            week_key = f"{today.isocalendar().year}-W{today.isocalendar().week:02d}"
            key = f"pending-reminder:{application.pk}:{application.status}:{week_key}"
            sent = send_customer_message(
                application.phone,
                f"Matoshree Cyber reminder: application {application.application_number} for {application.service.name} is still {application.get_status_display()}. Track it at {getattr(settings, 'BASE_URL', '').rstrip('/')}/track-application/",
                idempotency_key=key,
                prefer_whatsapp=getattr(settings, "NOTIFICATION_CHANNEL", "sms").lower() == "whatsapp",
            )
            app_count += int(sent)

        tomorrow = today + timedelta(days=1)
        appointments = Appointment.objects.filter(
            appointment_date=tomorrow, status__in=["Pending", "Confirmed"], notification_consent=True
        ).select_related("service")
        appointment_count = 0
        for appointment in appointments.iterator():
            sent = send_customer_message(
                appointment.phone,
                f"Matoshree Cyber appointment reminder: {appointment.service.name} on {appointment.appointment_date:%d %b %Y} at {appointment.appointment_time:%I:%M %p}. Please contact us if you need to reschedule.",
                idempotency_key=f"appointment-reminder:{appointment.pk}:{tomorrow.isoformat()}",
                prefer_whatsapp=getattr(settings, "NOTIFICATION_CHANNEL", "sms").lower() == "whatsapp",
            )
            appointment_count += int(sent)
        self.stdout.write(self.style.SUCCESS(
            f"Reminder run complete. Application reminders sent: {app_count}; appointment reminders sent: {appointment_count}."
        ))
