"""Shared scheduled job-feed snapshot for Render web and cron processes."""
from django.core.cache import cache
from datetime import date, datetime
import logging
from corematoshree.models import JobFeedSnapshot

logger = logging.getLogger(__name__)

CACHE_KEY = "matoshree_job_feed_snapshot_v1"
CACHE_SECONDS = 60 * 30


def get_job_feed():
    cached = cache.get(CACHE_KEY)
    if cached is not None:
        return cached
    snapshot = JobFeedSnapshot.objects.order_by("-fetched_at").first()
    if snapshot and isinstance(snapshot.payload, list):
        cache.set(CACHE_KEY, snapshot.payload, CACHE_SECONDS)
        return snapshot.payload
    from corematoshree.scraper import fetch_all_external_jobs
    try:
        jobs = fetch_all_external_jobs()
    except Exception:
        logger.exception("No saved job-feed snapshot exists and the live scrape failed")
        jobs = []
    cache.set(CACHE_KEY, jobs, CACHE_SECONDS)
    return jobs


def refresh_job_feed():
    from corematoshree.scraper import fetch_all_external_jobs
    jobs = fetch_all_external_jobs()
    serializable = []
    for item in jobs:
        row = {}
        for key, value in item.items():
            if isinstance(value, (date, datetime)):
                row[key] = value.isoformat()
            elif value is None or isinstance(value, (str, int, float, bool, list, dict)):
                row[key] = value
            else:
                row[key] = str(value)
        serializable.append(row)
    snapshot = JobFeedSnapshot.objects.create(payload=serializable)
    older_ids = list(JobFeedSnapshot.objects.exclude(pk=snapshot.pk).order_by("-fetched_at").values_list("pk", flat=True)[3:])
    if older_ids:
        JobFeedSnapshot.objects.filter(pk__in=older_ids).delete()
    cache.set(CACHE_KEY, serializable, CACHE_SECONDS)
    return len(serializable)
