import contextlib
import contextvars
import hashlib
import random
import threading
import time
from datetime import timedelta
from typing import Any, Callable, Optional, TypeVar
from django.core.cache import cache
from django.db import connection
from django.utils import timezone
from googleapiclient.errors import HttpError
from tracker.models import ExternalAnalyticsSnapshot, IntegrationSyncHistory, Website

T = TypeVar('T')

_sync_triggered_by: contextvars.ContextVar[str] = contextvars.ContextVar('sync_triggered_by', default='api')
_active_sync_locks: set[str] = set()
_active_sync_locks_guard = threading.Lock()

DEFAULT_SNAPSHOT_TTL_SECONDS = {
    'ga4': 900,       # 15 minutes
    'gsc': 1800,      # 30 minutes
    'gtm': 3600,      # 60 minutes
    'clarity': 10800, # 3 hours (protects Clarity's 10 req/day/project limit)
}

SCHEDULE_TTL_SECONDS = {
    'ga4': 6 * 3600,     # 6 hours
    'gtm': 12 * 3600,    # 12 hours
    'gsc': 12 * 3600,    # 12 hours
    'clarity': 24 * 3600, # 24 hours (once daily)
}

PROVIDER_MIN_DELAY_SECONDS = {
    'ga4': 0.5,
    'gtm': 3.0,
    'gsc': 0.5,
    'clarity': 1.0,
}


def _advisory_lock_id(lock_key: str) -> int:
    digest = hashlib.sha256(lock_key.encode('utf-8')).digest()[:8]
    return int.from_bytes(digest, 'big', signed=True)


@contextlib.contextmanager
def acquire_sync_lock(lock_key: str):
    """
    Acquire an in-process guard + PostgreSQL session advisory lock (with cache fallback
    on non-Postgres) and guarantee release on exit, failure, or exception.
    """
    in_proc_acquired = False
    pg_acquired = False
    use_pg = connection.vendor == 'postgresql'
    lock_id = _advisory_lock_id(lock_key)
    cache_key = f'wt_sync_lock:{lock_key}'

    try:
        with _active_sync_locks_guard:
            if lock_key not in _active_sync_locks:
                _active_sync_locks.add(lock_key)
                in_proc_acquired = True

        if not in_proc_acquired:
            yield False
            return

        if use_pg:
            with connection.cursor() as cur:
                cur.execute('SELECT pg_try_advisory_lock(%s)', [lock_id])
                row = cur.fetchone()
                pg_acquired = bool(row and row[0])
        else:
            pg_acquired = bool(cache.add(cache_key, 1, timeout=3600))
        yield pg_acquired
    finally:
        if pg_acquired:
            try:
                if use_pg:
                    with connection.cursor() as cur:
                        cur.execute('SELECT pg_advisory_unlock(%s)', [lock_id])
                else:
                    cache.delete(cache_key)
            except Exception:
                pass
        if in_proc_acquired:
            with _active_sync_locks_guard:
                _active_sync_locks.discard(lock_key)


def is_snapshot_fresh(
    website_id: int,
    provider: str,
    date_range_key: str = '30d',
    start_date: str = '',
    end_date: str = '',
    max_age_seconds: Optional[int] = None,
) -> bool:
    """Return True if a Connected snapshot exists within max_age_seconds."""
    ttl = SCHEDULE_TTL_SECONDS.get(provider, 3600) if max_age_seconds is None else max_age_seconds
    snap = ExternalAnalyticsSnapshot.objects.filter(
        website_id=website_id,
        provider=provider,
        date_range_key=date_range_key,
        start_date=start_date,
        end_date=end_date,
        connected=True,
    ).first()
    if not snap or not snap.fetched_at:
        return False
    return snap.fetched_at >= timezone.now() - timedelta(seconds=ttl)


def _is_retryable_error(exc: Exception) -> bool:
    if isinstance(exc, HttpError):
        status_code = getattr(exc.resp, 'status', None)
        return status_code in (429, 500, 502, 503, 504)
    msg = str(exc).lower()
    return any(k in msg for k in ('429', 'ratelimitexceeded', 'quota exceeded', '503', 'unavailable', 'deadline'))


def run_with_retry(fn: Callable[[], T], max_retries: int = 3, base_delay: float = 1.5) -> T:
    """Execute an API call with exponential backoff + jitter on transient 429/5xx errors."""
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt >= max_retries or not _is_retryable_error(exc):
                raise
            sleep_for = base_delay * (2 ** attempt) + random.uniform(0.1, 0.6)
            time.sleep(min(sleep_for, 12.0))
    raise last_exc  # pragma: no cover


def get_snapshot(
    website_id: int,
    provider: str,
    date_range_key: str = '30d',
    start_date: str = '',
    end_date: str = '',
    max_age_seconds: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    """
    Retrieve a stored ExternalAnalyticsSnapshot from PostgreSQL for an exact website_id.
    If max_age_seconds is provided and the snapshot is older, returns None.
    """
    qs = ExternalAnalyticsSnapshot.objects.filter(
        website_id=website_id,
        provider=provider,
        date_range_key=date_range_key,
        start_date=start_date,
        end_date=end_date,
    )
    snap = qs.first()
    if not snap:
        return None
    ttl = DEFAULT_SNAPSHOT_TTL_SECONDS.get(provider, 900) if max_age_seconds is None else max_age_seconds
    if ttl > 0 and snap.fetched_at < timezone.now() - timedelta(seconds=ttl):
        return None
    if not isinstance(snap.payload, dict) or not snap.payload:
        return None
    return snap.payload


def get_latest_provider_summary(website_id: int, provider: str) -> Optional[ExternalAnalyticsSnapshot]:
    """Return the most recent snapshot row for a website + provider regardless of date_range."""
    return (
        ExternalAnalyticsSnapshot.objects.filter(website_id=website_id, provider=provider)
        .order_by('-fetched_at')
        .first()
    )


def save_snapshot(
    website_id: int,
    provider: str,
    result: dict[str, Any],
    date_range_key: str = '30d',
    start_date: str = '',
    end_date: str = '',
    triggered_by: Optional[str] = None,
) -> None:
    """Persist an API response (or error status) into PostgreSQL ExternalAnalyticsSnapshot and IntegrationSyncHistory."""
    if not Website.objects.filter(id=website_id).exists():
        return
    actor = (triggered_by or _sync_triggered_by.get() or 'api')[:40]
    status_str = str(result.get('status', 'Error'))[:30]
    is_conn = bool(result.get('connected', False))
    err_msg = str(result.get('error', '') or '')
    ExternalAnalyticsSnapshot.objects.update_or_create(
        website_id=website_id,
        provider=provider,
        date_range_key=date_range_key,
        start_date=start_date,
        end_date=end_date,
        defaults={
            'status': status_str,
            'connected': is_conn,
            'error_message': err_msg,
            'payload': result,
        },
    )
    IntegrationSyncHistory.objects.create(
        website_id=website_id,
        provider=provider,
        date_range_key=date_range_key,
        status=status_str,
        connected=is_conn,
        error_message=err_msg,
        triggered_by=actor,
    )


def get_clarity_daily_request_count(website_id: int) -> int:
    """Return how many Clarity API calls have been logged today (UTC) for this website."""
    today_start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return IntegrationSyncHistory.objects.filter(
        website_id=website_id,
        provider='clarity',
        synced_at__gte=today_start,
    ).count()


def sync_website_integrations(
    site: dict[str, Any],
    preset: str = '30d',
    start_date: str = '',
    end_date: str = '',
    force_refresh: bool = True,
    include_clarity: bool = True,
    providers: Optional[list[str]] = None,
    stale_only: bool = False,
    triggered_by: str = 'api',
) -> dict[str, Any]:
    """Sync selected providers for one website and persist snapshots + IntegrationSyncHistory."""
    from .clarity_service import fetch_clarity_metrics
    from .ga4_service import fetch_ga4_report
    from .gsc_service import fetch_gsc_report
    from .gtm_service import fetch_gtm_details
    from ..utils.authentication import get_clarity_api_token

    selected = set(providers or ['ga4', 'gtm', 'gsc', 'clarity'])
    wid = site['website_id']
    results: dict[str, Any] = {'website_id': wid, 'domain': site['domain'], 'skipped': []}

    token = _sync_triggered_by.set(triggered_by)
    try:
        if 'ga4' in selected and site.get('ga4_property_id'):
            if stale_only and is_snapshot_fresh(wid, 'ga4', preset, start_date, end_date):
                results['skipped'].append('ga4')
            else:
                results['ga4'] = fetch_ga4_report(site, preset, start_date, end_date, force_refresh=force_refresh)

        if 'gtm' in selected and site.get('gtm_container_id'):
            if stale_only and is_snapshot_fresh(wid, 'gtm', 'default'):
                results['skipped'].append('gtm')
            else:
                results['gtm'] = fetch_gtm_details(site, force_refresh=force_refresh)

        if 'gsc' in selected and site.get('gsc_site_url'):
            if stale_only and is_snapshot_fresh(wid, 'gsc', preset, start_date, end_date):
                results['skipped'].append('gsc')
            else:
                results['gsc'] = fetch_gsc_report(site, preset, start_date, end_date, force_refresh=force_refresh)

        if 'clarity' in selected and include_clarity and site.get('clarity_project_id'):
            has_token = bool(
                get_clarity_api_token(
                    site.get('clarity_api_token_env', 'CLARITY_API_TOKEN'),
                    slug=site.get('slug', ''),
                )
            )
            clarity_key = '1d' if preset in ('today', 'yesterday') else '3d'
            if not has_token or (stale_only and is_snapshot_fresh(wid, 'clarity', clarity_key)):
                results['skipped'].append('clarity')
            else:
                results['clarity'] = fetch_clarity_metrics(site, preset, force_refresh=force_refresh)
    finally:
        _sync_triggered_by.reset(token)

    results['synced_at'] = timezone.now().isoformat()
    return results


def sync_all_websites_integrations(
    preset: str = '30d',
    start_date: str = '',
    end_date: str = '',
    force_refresh: bool = True,
    include_clarity: bool = False,
    delay_seconds: Optional[float] = None,
    provider: str = 'all',
    website_id: Optional[int] = None,
    stale_only: bool = False,
    triggered_by: str = 'api',
) -> dict[str, Any]:
    """
    Rate-limit-safe sequential sync across PostgreSQL websites, protected by a
    PostgreSQL advisory lock to prevent overlapping jobs across processes.
    """
    from .website_config_service import get_all_websites

    norm_provider = (provider or 'all').strip().lower()
    providers = ['ga4', 'gtm', 'gsc', 'clarity'] if norm_provider == 'all' else [norm_provider]
    effective_include_clarity = include_clarity or norm_provider == 'clarity'
    effective_delay = (
        PROVIDER_MIN_DELAY_SECONDS.get(norm_provider, 0.5)
        if delay_seconds is None
        else float(delay_seconds)
    )
    lock_key = f'sync:{norm_provider}:{website_id or "all"}'

    with acquire_sync_lock(lock_key) as acquired:
        if not acquired:
            return {
                'locked': True,
                'synced_websites': 0,
                'skipped_websites': 0,
                'provider': norm_provider,
                'message': f'Another sync job is already running for {lock_key}.',
                'synced_at': timezone.now().isoformat(),
            }

        sites = get_all_websites()
        if website_id is not None:
            sites = [s for s in sites if s['website_id'] == int(website_id)]

        results = []
        skipped_count = 0
        for idx, site in enumerate(sites):
            res = sync_website_integrations(
                site,
                preset=preset,
                start_date=start_date,
                end_date=end_date,
                force_refresh=force_refresh,
                include_clarity=effective_include_clarity,
                providers=providers,
                stale_only=stale_only,
                triggered_by=triggered_by,
            )
            did_sync = any(k in res for k in ('ga4', 'gtm', 'gsc', 'clarity'))
            if did_sync:
                results.append(res)
                if effective_delay > 0 and idx < len(sites) - 1:
                    time.sleep(effective_delay)
            else:
                skipped_count += 1

        return {
            'locked': False,
            'provider': norm_provider,
            'synced_websites': len(results),
            'skipped_websites': skipped_count,
            'results': results,
            'synced_at': timezone.now().isoformat(),
        }
