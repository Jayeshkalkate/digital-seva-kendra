from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Refresh the shared job feed and send idempotent customer reminders."

    def handle(self, *args, **options):
        failures = []
        for command_name in ("refresh_job_feed", "send_pending_reminders"):
            try:
                call_command(command_name)
            except Exception as exc:  # keep the independent task running if one provider/source fails
                failures.append((command_name, exc))
                self.stderr.write(self.style.ERROR(f"{command_name} failed: {exc}"))
        if failures:
            raise CommandError(
                "One or more scheduled tasks failed: "
                + ", ".join(name for name, _ in failures)
            )
        self.stdout.write(self.style.SUCCESS("Scheduled Digital Seva Kendra tasks completed."))
