import os
from typing import Any, Optional
import requests
from django.core.cache import cache
from django.utils import timezone
from ..utils.authentication import get_clarity_api_token
from ..utils.error_handler import build_service_status
from .snapshot_service import (
    acquire_sync_lock,
    get_clarity_daily_request_count,
    get_snapshot,
    save_snapshot,
)

CLARITY_EXPORT_URL = 'https://www.clarity.ms/export-data/api/v1/project-live-insights'
CLARITY_DAILY_LIMIT = 10


def _clarity_days_from_preset(preset: str) -> int:
    # Clarity Data Export API supports numOfDays: 1, 2, or 3
    if preset in ('today', 'yesterday', '1d'):
        return 1
    if preset == '2d':
        return 2
    return 3


def _to_number(val: Any) -> Optional[float]:
    if val is None or val == '':
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _sum_field(items: list[dict[str, Any]], keys: tuple[str, ...]) -> Optional[float]:
    found = False
    total = 0.0
    for item in items:
        if not isinstance(item, dict):
            continue
        for k in keys:
            if k in item and item[k] is not None:
                num = _to_number(item[k])
                if num is not None:
                    total += num
                    found = True
                    break
    return total if found else None


def _avg_field(items: list[dict[str, Any]], keys: tuple[str, ...]) -> Optional[float]:
    vals: list[float] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        for k in keys:
            if k in item and item[k] is not None:
                num = _to_number(item[k])
                if num is not None:
                    vals.append(num)
                    break
    return round(sum(vals) / len(vals), 2) if vals else None


def _extract_clarity_summary(metrics_map: dict[str, Any]) -> dict[str, Optional[float]]:
    """Extract only metrics actually present in the Clarity API response; missing = None (unavailable)."""
    traffic = metrics_map.get('Traffic') if isinstance(metrics_map.get('Traffic'), list) else []
    scroll = metrics_map.get('ScrollDepth') if isinstance(metrics_map.get('ScrollDepth'), list) else []
    engage = metrics_map.get('EngagementTime') if isinstance(metrics_map.get('EngagementTime'), list) else []
    dead = metrics_map.get('DeadClickCount') if isinstance(metrics_map.get('DeadClickCount'), list) else []
    rage = metrics_map.get('RageClickCount') if isinstance(metrics_map.get('RageClickCount'), list) else []

    sessions = _sum_field(traffic, ('totalSessionCount', 'sessionsCount'))
    distinct_users = _sum_field(traffic, ('distinctUserCount', 'distantUserCount'))
    pages_per_session = _avg_field(traffic, ('pagesPerSessionPercentage', 'PagesPerSessionPercentage', 'pagesPerSession'))
    scroll_depth = _avg_field(scroll, ('averageScrollDepth',))
    engagement_time = _avg_field(engage, ('activeTime', 'totalTime'))
    dead_clicks = _sum_field(dead, ('subTotal', 'sessionsWithMetricPercentage', 'sessionsCount'))
    rage_clicks = _sum_field(rage, ('subTotal', 'sessionsWithMetricPercentage', 'sessionsCount'))

    return {
        'sessions': int(sessions) if sessions is not None else None,
        'distinct_users': int(distinct_users) if distinct_users is not None else None,
        'pages_per_session': pages_per_session,
        'scroll_depth': scroll_depth,
        'engagement_time': engagement_time,
        'dead_clicks': int(dead_clicks) if dead_clicks is not None else None,
        'rage_clicks': int(rage_clicks) if rage_clicks is not None else None,
    }


def fetch_clarity_metrics(
    website: dict[str, Any],
    preset: str = '30d',
    force_refresh: bool = False,
) -> dict[str, Any]:
    project_id = str(website.get('clarity_project_id', '')).strip()
    if not project_id:
        return build_service_status(
            configured=False,
            connected=False,
            error='Clarity Project ID is not configured for this website.',
        )

    token = get_clarity_api_token(
        website.get('clarity_api_token_env', 'CLARITY_API_TOKEN'),
        slug=website.get('slug', ''),
    )
    if not token:
        return build_service_status(
            configured=True,
            connected=False,
            error='Clarity API token not configured on server.',
            data={'project_id': project_id},
        )

    num_days = _clarity_days_from_preset(preset)
    cache_key = f'analytics:clarity:{website["website_id"]}:{num_days}'
    if not force_refresh:
        cached = cache.get(cache_key)
        if cached:
            return cached
        snap = get_snapshot(website['website_id'], 'clarity', f'{num_days}d')
        if snap:
            cache.set(cache_key, snap, timeout=900)
            return snap

    daily_used = get_clarity_daily_request_count(website['website_id'])
    if daily_used >= CLARITY_DAILY_LIMIT:
        existing = get_snapshot(website['website_id'], 'clarity', f'{num_days}d', max_age_seconds=86400)
        if existing:
            return existing
        return build_service_status(
            configured=True,
            connected=False,
            error=f'Daily Clarity API quota reached ({daily_used}/{CLARITY_DAILY_LIMIT} requests today). Try again tomorrow.',
            data={'project_id': project_id, 'daily_requests_used': daily_used, 'daily_requests_limit': CLARITY_DAILY_LIMIT},
        )

    timeout = int(os.getenv('CLARITY_API_TIMEOUT', '15'))
    wid = website['website_id']
    with acquire_sync_lock(f'clarity:{wid}') as acquired:
        if not acquired:
            return build_service_status(
                configured=True,
                connected=False,
                error='Clarity synchronization already in progress for this website.',
                data={'project_id': project_id, 'daily_requests_used': daily_used, 'daily_requests_limit': CLARITY_DAILY_LIMIT},
            )

        try:
            resp = requests.get(
                CLARITY_EXPORT_URL,
                params={'numOfDays': num_days, 'dimension1': 'Device'},
                headers={
                    'Authorization': f'Bearer {token}',
                    'Content-Type': 'application/json',
                },
                timeout=timeout,
            )
            if resp.status_code == 429:
                err_payload = build_service_status(
                    configured=True,
                    connected=False,
                    error='Microsoft Clarity daily API rate limit exceeded (429). Try again later.',
                    data={'project_id': project_id, 'http_status': 429, 'daily_requests_used': daily_used + 1, 'daily_requests_limit': CLARITY_DAILY_LIMIT},
                )
                save_snapshot(wid, 'clarity', err_payload, f'{num_days}d')
                return err_payload
            if resp.status_code in (401, 403):
                err_payload = build_service_status(
                    configured=True,
                    connected=False,
                    error=f'Microsoft Clarity API authentication failed (HTTP {resp.status_code}).',
                    data={'project_id': project_id, 'http_status': resp.status_code, 'daily_requests_used': daily_used + 1, 'daily_requests_limit': CLARITY_DAILY_LIMIT},
                )
                save_snapshot(wid, 'clarity', err_payload, f'{num_days}d')
                return err_payload
            resp.raise_for_status()

            try:
                raw = resp.json()
            except ValueError:
                err_payload = build_service_status(
                    configured=True,
                    connected=False,
                    error='Malformed Clarity API response (invalid JSON).',
                    data={'project_id': project_id, 'http_status': resp.status_code, 'daily_requests_used': daily_used + 1, 'daily_requests_limit': CLARITY_DAILY_LIMIT},
                )
                save_snapshot(wid, 'clarity', err_payload, f'{num_days}d')
                return err_payload

            if not isinstance(raw, list):
                err_payload = build_service_status(
                    configured=True,
                    connected=False,
                    error='Malformed Clarity API response (expected list of metrics).',
                    data={'project_id': project_id, 'http_status': resp.status_code, 'daily_requests_used': daily_used + 1, 'daily_requests_limit': CLARITY_DAILY_LIMIT},
                )
                save_snapshot(wid, 'clarity', err_payload, f'{num_days}d')
                return err_payload

            metrics_map: dict[str, Any] = {}
            metric_names: list[str] = []
            for entry in raw:
                if not isinstance(entry, dict):
                    continue
                name = entry.get('metricName')
                if name:
                    metric_names.append(str(name))
                    metrics_map[str(name)] = entry.get('information', [])

            summary = _extract_clarity_summary(metrics_map)
            payload = build_service_status(
                configured=True,
                connected=True,
                last_fetched=timezone.now().isoformat(),
                reporting_period=f'Last {num_days} day(s) (Clarity Export API max 3 days)',
                data={
                    'project_id': project_id,
                    'http_status': resp.status_code,
                    'dashboard_url': f'https://clarity.microsoft.com/projects/view/{project_id}/dashboard',
                    'daily_requests_used': daily_used + 1,
                    'daily_requests_limit': CLARITY_DAILY_LIMIT,
                    'metric_names': metric_names,
                    'summary': summary,
                    'raw_metrics': metrics_map,
                    'traffic': metrics_map.get('Traffic', []),
                    'engagement_time': metrics_map.get('EngagementTime', []),
                    'scroll_depth': metrics_map.get('ScrollDepth', []),
                    'dead_clicks': metrics_map.get('DeadClickCount', []),
                    'rage_clicks': metrics_map.get('RageClickCount', []),
                    'quick_backs': metrics_map.get('QuickbackClick', []),
                    'popular_pages': metrics_map.get('PopularPages', []),
                    'devices': metrics_map.get('Device', []),
                    'browsers': metrics_map.get('Browser', []),
                },
            )
            cache.set(cache_key, payload, timeout=900)
            save_snapshot(wid, 'clarity', payload, f'{num_days}d')
            return payload
        except requests.RequestException as exc:
            err_payload = build_service_status(
                configured=True,
                connected=False,
                error=f'Clarity API request failed: {exc}',
                data={'project_id': project_id, 'daily_requests_used': daily_used + 1, 'daily_requests_limit': CLARITY_DAILY_LIMIT},
            )
            save_snapshot(wid, 'clarity', err_payload, f'{num_days}d')
            return err_payload
