from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Optional
from django.utils import timezone
from tracker.models import ExternalAnalyticsSnapshot
from .website_config_service import get_all_websites, get_google_account

STALE_THRESHOLD_SECONDS = {
    'ga4': 3600,      # 1 hour
    'gsc': 7200,      # 2 hours
    'gtm': 21600,     # 6 hours
    'clarity': 21600, # 6 hours
}


def resolve_reporting_period(preset: str, start_date: str = '', end_date: str = '') -> dict[str, str]:
    today = date.today()
    p = (preset or '30d').strip().lower()
    if p == 'today':
        s = today.isoformat()
        return {'preset': 'today', 'start_date': s, 'end_date': s, 'label': f'{s} (Today)'}
    if p == 'yesterday':
        y = (today - timedelta(days=1)).isoformat()
        return {'preset': 'yesterday', 'start_date': y, 'end_date': y, 'label': f'{y} (Yesterday)'}
    if p == '7d':
        s = (today - timedelta(days=6)).isoformat()
        return {'preset': '7d', 'start_date': s, 'end_date': today.isoformat(), 'label': 'Last 7 Days'}
    if p == 'month':
        s = today.replace(day=1).isoformat()
        return {'preset': 'month', 'start_date': s, 'end_date': today.isoformat(), 'label': 'This Month'}
    if p == 'custom' and start_date and end_date:
        return {'preset': 'custom', 'start_date': start_date, 'end_date': end_date, 'label': f'{start_date} to {end_date}'}
    s = (today - timedelta(days=29)).isoformat()
    return {'preset': '30d', 'start_date': s, 'end_date': today.isoformat(), 'label': 'Last 30 Days'}


def _pick_snapshot(
    website_id: int,
    provider: str,
    preset: str = '30d',
    start_date: str = '',
    end_date: str = '',
) -> Optional[ExternalAnalyticsSnapshot]:
    """
    Pick the matching PostgreSQL snapshot for a website + provider.
    Prefers exact (preset, start_date, end_date) match, then falls back to the latest snapshot for that provider.
    """
    exact = ExternalAnalyticsSnapshot.objects.filter(
        website_id=website_id,
        provider=provider,
        date_range_key=preset,
        start_date=start_date,
        end_date=end_date,
    ).first()
    if exact:
        return exact
    return (
        ExternalAnalyticsSnapshot.objects.filter(website_id=website_id, provider=provider)
        .order_by('-fetched_at')
        .first()
    )


def get_snapshot_state(
    website_id: int,
    provider: str,
    configured: bool,
    enabled: bool = True,
    preset: str = '30d',
    start_date: str = '',
    end_date: str = '',
) -> dict[str, Any]:
    """
    Read-only PostgreSQL snapshot state for a single website + provider.
    Never makes external API calls and never treats missing/error data as zero.
    """
    if not enabled:
        return {
            'configured': configured,
            'connected': False,
            'status': 'Disabled',
            'is_stale': False,
            'last_synced': None,
            'error': '',
            'reporting_period': '',
            'data': None,
        }
    if not configured:
        return {
            'configured': False,
            'connected': False,
            'status': 'Not Configured',
            'is_stale': False,
            'last_synced': None,
            'error': '',
            'reporting_period': '',
            'data': None,
        }

    snap = _pick_snapshot(website_id, provider, preset, start_date, end_date)
    if not snap:
        return {
            'configured': True,
            'connected': False,
            'status': 'No Data',
            'is_stale': False,
            'last_synced': None,
            'error': 'No PostgreSQL snapshot synced yet.',
            'reporting_period': '',
            'data': None,
        }

    threshold = STALE_THRESHOLD_SECONDS.get(provider, 3600)
    is_stale = bool(snap.fetched_at and snap.fetched_at < timezone.now() - timedelta(seconds=threshold))
    payload = snap.payload if isinstance(snap.payload, dict) else {}

    return {
        'configured': True,
        'connected': bool(snap.connected),
        'status': snap.status or ('Connected' if snap.connected else 'Error'),
        'is_stale': is_stale,
        'last_synced': snap.fetched_at.isoformat() if snap.fetched_at else None,
        'error': snap.error_message or payload.get('error', ''),
        'reporting_period': payload.get('reporting_period', ''),
        'data': payload.get('data') if snap.connected else None,
    }


def build_analytics_dashboard_aggregate(
    preset: str = '30d',
    start_date: str = '',
    end_date: str = '',
) -> dict[str, Any]:
    """
    Aggregate GA4 and GSC metrics strictly from valid, deduplicated PostgreSQL snapshots.
    GTM provides container/tag/publishing counts only; Clarity provides API-returned metrics only.
    """
    period = resolve_reporting_period(preset, start_date, end_date)
    sites = get_all_websites()

    seen_website_ids: set[int] = set()
    seen_ga4_props: set[str] = set()
    seen_gsc_urls: set[str] = set()

    ga4_users = 0
    ga4_active = 0
    ga4_sessions = 0
    ga4_page_views = 0
    ga4_organic = 0
    ga4_included = 0
    ga4_stale = 0
    ga4_sync_times: list[str] = []
    ga4_trend_map: dict[str, dict[str, int]] = defaultdict(lambda: {'users': 0, 'page_views': 0})

    gsc_clicks = 0
    gsc_impressions = 0
    gsc_pos_sum = 0.0
    gsc_pos_count = 0
    gsc_included = 0
    gsc_stale = 0
    gsc_sync_times: list[str] = []
    gsc_trend_map: dict[str, dict[str, int]] = defaultdict(lambda: {'clicks': 0, 'impressions': 0})

    gtm_connected = 0
    gtm_published = 0
    gtm_errors = 0

    clarity_connected = 0
    clarity_errors = 0

    per_website_rows: list[dict[str, Any]] = []

    for site in sites:
        wid = int(site['website_id'])
        if wid in seen_website_ids:
            continue
        seen_website_ids.add(wid)

        enabled = bool(site.get('enabled', True))
        ga4_prop = str(site.get('ga4_property_id', '')).strip()
        gtm_cont = str(site.get('gtm_container_id', '')).strip()
        gsc_url = str(site.get('gsc_site_url', '')).strip()
        clarity_id = str(site.get('clarity_project_id', '')).strip()

        ga4_state = get_snapshot_state(wid, 'ga4', bool(ga4_prop), enabled, preset, start_date, end_date)
        gtm_state = get_snapshot_state(wid, 'gtm', bool(gtm_cont), enabled, 'default')
        gsc_state = get_snapshot_state(wid, 'gsc', bool(gsc_url), enabled, preset, start_date, end_date)
        clarity_state = get_snapshot_state(wid, 'clarity', bool(clarity_id), enabled, preset)

        # GA4 aggregation (deduplicated by property ID)
        site_ga4_metrics = None
        if ga4_state['connected'] and isinstance(ga4_state['data'], dict) and ga4_prop not in seen_ga4_props:
            seen_ga4_props.add(ga4_prop)
            d = ga4_state['data']
            ga4_included += 1
            if ga4_state['is_stale']:
                ga4_stale += 1
            if ga4_state['last_synced']:
                ga4_sync_times.append(ga4_state['last_synced'])

            u = d.get('total_users')
            au = d.get('active_users')
            sess = d.get('sessions')
            pv = d.get('page_views')
            org = d.get('organic_traffic')

            if isinstance(u, (int, float)):
                ga4_users += int(u)
            if isinstance(au, (int, float)):
                ga4_active += int(au)
            if isinstance(sess, (int, float)):
                ga4_sessions += int(sess)
            if isinstance(pv, (int, float)):
                ga4_page_views += int(pv)
            if isinstance(org, (int, float)):
                ga4_organic += int(org)

            for pt in d.get('trend') or []:
                dt = str(pt.get('date', ''))
                if len(dt) == 8 and dt.isdigit():
                    dt = f'{dt[:4]}-{dt[4:6]}-{dt[6:8]}'
                if dt:
                    ga4_trend_map[dt]['users'] += int(pt.get('users', 0) or 0)
                    ga4_trend_map[dt]['page_views'] += int(pt.get('page_views', 0) or 0)

            site_ga4_metrics = {
                'total_users': u,
                'active_users': au,
                'sessions': sess,
                'page_views': pv,
                'organic_traffic': org,
            }

        # GSC aggregation (deduplicated by site URL)
        site_gsc_metrics = None
        if gsc_state['connected'] and isinstance(gsc_state['data'], dict) and gsc_url not in seen_gsc_urls:
            seen_gsc_urls.add(gsc_url)
            gd = gsc_state['data']
            gsc_included += 1
            if gsc_state['is_stale']:
                gsc_stale += 1
            if gsc_state['last_synced']:
                gsc_sync_times.append(gsc_state['last_synced'])

            cl = gd.get('clicks')
            imp = gd.get('impressions')
            ctr = gd.get('ctr')
            pos = gd.get('avg_position')

            if isinstance(cl, (int, float)):
                gsc_clicks += int(cl)
            if isinstance(imp, (int, float)):
                gsc_impressions += int(imp)
            if isinstance(pos, (int, float)) and pos > 0:
                gsc_pos_sum += float(pos)
                gsc_pos_count += 1

            for pt in gd.get('trend') or []:
                dt = str(pt.get('date', ''))
                if dt:
                    gsc_trend_map[dt]['clicks'] += int(pt.get('clicks', 0) or 0)
                    gsc_trend_map[dt]['impressions'] += int(pt.get('impressions', 0) or 0)

            site_gsc_metrics = {
                'clicks': cl,
                'impressions': imp,
                'ctr': ctr,
                'avg_position': pos,
            }

        # GTM (container / tag / publishing info ONLY — never visitor analytics)
        site_gtm_info = None
        if gtm_state['connected'] and isinstance(gtm_state['data'], dict):
            gtm_connected += 1
            td = gtm_state['data']
            if td.get('published_version'):
                gtm_published += 1
            site_gtm_info = {
                'container_id': td.get('container_id'),
                'container_status': td.get('container_status'),
                'tags_count': td.get('tags_count'),
                'triggers_count': td.get('triggers_count'),
            }
        elif gtm_state['status'] == 'Error':
            gtm_errors += 1

        # Clarity (API-returned metrics ONLY)
        site_clarity_metrics = None
        if clarity_state['connected'] and isinstance(clarity_state['data'], dict):
            clarity_connected += 1
            cd = clarity_state['data']
            site_clarity_metrics = {
                'project_id': cd.get('project_id'),
                'dead_clicks_count': len(cd.get('dead_clicks') or []),
                'rage_clicks_count': len(cd.get('rage_clicks') or []),
                'scroll_depth': cd.get('scroll_depth') or [],
            }
        elif clarity_state['status'] == 'Error':
            clarity_errors += 1

        per_website_rows.append({
            'website_id': wid,
            'website_name': site.get('website_name', ''),
            'domain': site.get('domain', ''),
            'ga4_status': ga4_state['status'],
            'ga4_is_stale': ga4_state['is_stale'],
            'ga4_last_synced': ga4_state['last_synced'],
            'ga4_error': ga4_state['error'],
            'ga4': site_ga4_metrics,
            'gsc_status': gsc_state['status'],
            'gsc_is_stale': gsc_state['is_stale'],
            'gsc_last_synced': gsc_state['last_synced'],
            'gsc_error': gsc_state['error'],
            'gsc': site_gsc_metrics,
            'gtm_status': gtm_state['status'],
            'gtm_is_stale': gtm_state['is_stale'],
            'gtm_error': gtm_state['error'],
            'gtm': site_gtm_info,
            'clarity_status': clarity_state['status'],
            'clarity_is_stale': clarity_state['is_stale'],
            'clarity_error': clarity_state['error'],
            'clarity': site_clarity_metrics,
        })

    all_sync_times = ga4_sync_times + gsc_sync_times
    ga4_trend = [
        {'date': dt, 'users': vals['users'], 'page_views': vals['page_views']}
        for dt, vals in sorted(ga4_trend_map.items())
    ]
    gsc_trend = [
        {'date': dt, 'clicks': vals['clicks'], 'impressions': vals['impressions']}
        for dt, vals in sorted(gsc_trend_map.items())
    ]

    return {
        'google_account': get_google_account(),
        'date_range': period,
        'total_websites': len(seen_website_ids),
        'last_successful_sync': max(all_sync_times) if all_sync_times else None,
        'ga4': {
            'included_websites': ga4_included,
            'stale_websites': ga4_stale,
            'last_successful_sync': max(ga4_sync_times) if ga4_sync_times else None,
            'total_users': ga4_users if ga4_included > 0 else None,
            'active_users': ga4_active if ga4_included > 0 else None,
            'sessions': ga4_sessions if ga4_included > 0 else None,
            'page_views': ga4_page_views if ga4_included > 0 else None,
            'organic_traffic': ga4_organic if ga4_included > 0 else None,
            'daily_trend': ga4_trend,
        },
        'gsc': {
            'included_websites': gsc_included,
            'stale_websites': gsc_stale,
            'last_successful_sync': max(gsc_sync_times) if gsc_sync_times else None,
            'clicks': gsc_clicks if gsc_included > 0 else None,
            'impressions': gsc_impressions if gsc_included > 0 else None,
            'ctr': round((gsc_clicks / gsc_impressions) * 100, 2) if (gsc_included > 0 and gsc_impressions > 0) else None,
            'avg_position': round(gsc_pos_sum / gsc_pos_count, 1) if gsc_pos_count > 0 else None,
            'daily_trend': gsc_trend,
        },
        'gtm': {
            'connected_websites': gtm_connected,
            'published_containers': gtm_published,
            'error_websites': gtm_errors,
        },
        'clarity': {
            'connected_websites': clarity_connected,
            'error_websites': clarity_errors,
        },
        'websites': per_website_rows,
    }
