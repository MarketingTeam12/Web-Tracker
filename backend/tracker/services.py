import time
import requests
from django.utils import timezone
from .models import ActivityLog, Website

FAILURE_THRESHOLD = 2
DEFAULT_TIMEOUT_SECONDS = 8


def check_website_uptime(website: Website, actor: str = 'System Monitor') -> Website:
    """
    Perform a safe HTTP uptime check with timeout and retry threshold.
    Does not mark a website Down on a single transient network failure.
    Preserves previous last_successful_check timestamp.
    """
    now = timezone.now()
    start = time.monotonic()
    is_up = False
    status_code = None
    error_message = ''

    try:
        response = requests.get(
            website.url,
            timeout=DEFAULT_TIMEOUT_SECONDS,
            allow_redirects=True,
            headers={'User-Agent': 'WebsiteTraker-UptimeMonitor/1.0'},
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        status_code = response.status_code
        is_up = 200 <= status_code < 400
    except requests.RequestException as exc:
        elapsed_ms = None
        error_message = str(exc)

    website.last_checked = now
    website.http_status_code = status_code

    if is_up:
        website.status = 'Live'
        website.response_time = elapsed_ms
        website.consecutive_failures = 0
        website.last_successful_check = now
        detail = f'HTTP {status_code} in {elapsed_ms} ms.'
    else:
        website.consecutive_failures += 1
        if website.consecutive_failures >= FAILURE_THRESHOLD:
            website.status = 'Down'
            detail = f'Marked Down after {website.consecutive_failures} consecutive failures. {error_message or f"HTTP {status_code}"}'
        else:
            detail = f'Transient failure #{website.consecutive_failures} (threshold {FAILURE_THRESHOLD}); keeping previous status ({website.status}).'

    website.save()

    ActivityLog.objects.create(
        website=website,
        website_name=website.name,
        action=f'Status Checked — {website.status}',
        category='Uptime',
        actor=actor,
        details=detail,
    )
    return website
