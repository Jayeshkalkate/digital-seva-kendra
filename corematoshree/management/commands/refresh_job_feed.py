from django.core.management.base import BaseCommand
from corematoshree.services.job_feed import refresh_job_feed


class Command(BaseCommand):
    help = "Scrape external job sources and persist a shared cached feed snapshot."

    def handle(self, *args, **options):
        count = refresh_job_feed()
        self.stdout.write(self.style.SUCCESS(f"Saved {count} external job listings."))
