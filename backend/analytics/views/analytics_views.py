from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from tracker.models import ExternalAnalyticsSnapshot, IntegrationSyncHistory
from tracker.permissions import IsDeveloperOrReadOnly
from ..serializers import sanitize_website_config
from ..services.aggregation_service import build_analytics_dashboard_aggregate, get_snapshot_state
from ..services.clarity_service import fetch_clarity_metrics
from ..services.ga4_service import discover_ga4_properties, fetch_all_ga4_realtime, fetch_ga4_realtime, fetch_ga4_report
from ..services.gsc_service import discover_gsc_properties, fetch_gsc_report
from ..services.gtm_service import discover_gtm_containers, fetch_gtm_details
from ..services.heatmap_service import get_clarity_heatmap_links
from ..services.snapshot_service import get_latest_provider_summary, sync_all_websites_integrations, sync_website_integrations
from ..services.website_config_service import get_all_websites, get_google_account, get_website_by_id
from ..utils.authentication import get_clarity_api_token, get_google_oauth_status


def _date_params(request):
    return (
        request.query_params.get('date_range', '30d'),
        request.query_params.get('start_date', ''),
        request.query_params.get('end_date', ''),
    )


def _site_summary_row(site, preset='30d', start_date='', end_date='', force_refresh=False):
    safe = sanitize_website_config(site)
    if not safe['enabled']:
        return {
            **safe,
            'ga4_status': 'Disabled',
            'gtm_status': 'Disabled',
            'clarity_status': 'Disabled',
            'visitors': None,
            'active_users': None,
            'sessions': None,
            'organic_traffic': None,
            'last_synced': None,
            'errors': [],
        }

    if force_refresh:
        ga4 = fetch_ga4_report(site, preset, start_date, end_date, force_refresh=True)
        gtm = fetch_gtm_details(site, force_refresh=True)
        gsc = fetch_gsc_report(site, preset, start_date, end_date, force_refresh=True)
        clarity = fetch_clarity_metrics(site, preset, force_refresh=True)
    else:
        wid = site['website_id']
        ga4 = get_snapshot_state(wid, 'ga4', safe['ga4_configured'], True, preset, start_date, end_date)
        gtm = get_snapshot_state(wid, 'gtm', safe['gtm_configured'], True, 'default')
        gsc = get_snapshot_state(wid, 'gsc', safe['gsc_configured'], True, preset, start_date, end_date)
        clarity = get_snapshot_state(wid, 'clarity', safe['clarity_configured'], True, preset)

    errors = [s['error'] for s in (ga4, gtm, gsc, clarity) if s.get('error')]
    ga4_data = ga4.get('data') or {}

    return {
        **safe,
        'ga4_status': ga4['status'],
        'gtm_status': gtm['status'],
        'gsc_status': gsc['status'],
        'clarity_status': clarity['status'],
        'visitors': ga4_data.get('total_users') if ga4['connected'] else None,
        'active_users': ga4_data.get('active_users') if ga4['connected'] else None,
        'sessions': ga4_data.get('sessions') if ga4['connected'] else None,
        'organic_traffic': ga4_data.get('organic_traffic') if ga4['connected'] else None,
        'last_synced': ga4.get('last_synced') or ga4.get('last_fetched') or gsc.get('last_synced') or gsc.get('last_fetched') or clarity.get('last_synced') or clarity.get('last_fetched') or gtm.get('last_synced') or gtm.get('last_fetched') or None,
        'errors': errors,
    }


@api_view(['GET'])
def analytics_websites_list_view(request):
    preset, start_date, end_date = _date_params(request)
    sites = get_all_websites()
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(lambda s: _site_summary_row(s, preset, start_date, end_date), sites))
    return Response({
        'google_account': get_google_account(),
        'total_websites': len(rows),
        'websites': rows,
    })


@api_view(['GET'])
def analytics_overview_view(request):
    preset, start_date, end_date = _date_params(request)
    sites = get_all_websites()
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(lambda s: _site_summary_row(s, preset, start_date, end_date), sites))

    ga4_connected = sum(1 for r in rows if r['ga4_status'] == 'Connected')
    gtm_connected = sum(1 for r in rows if r['gtm_status'] == 'Connected')
    gsc_connected = sum(1 for r in rows if r['gsc_status'] == 'Connected')
    clarity_connected = sum(1 for r in rows if r['clarity_status'] == 'Connected')
    error_sites = sum(
        1
        for r in rows
        if r['ga4_status'] == 'Error'
        or r['gtm_status'] == 'Error'
        or r['gsc_status'] == 'Error'
        or r['clarity_status'] == 'Error'
    )
    synced_times = [r['last_synced'] for r in rows if r['last_synced']]

    return Response({
        'google_account': get_google_account(),
        'total_websites': len(rows),
        'ga4_connected': ga4_connected,
        'gtm_connected': gtm_connected,
        'gsc_connected': gsc_connected,
        'clarity_connected': clarity_connected,
        'websites_with_errors': error_sites,
        'last_successful_fetch': max(synced_times) if synced_times else None,
    })


@api_view(['GET'])
def analytics_website_detail_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    preset, start_date, end_date = _date_params(request)
    safe = sanitize_website_config(site)
    wid = site['website_id']
    return Response({
        'website': safe,
        'ga4': get_snapshot_state(wid, 'ga4', safe['ga4_configured'], safe['enabled'], preset, start_date, end_date),
        'gtm': get_snapshot_state(wid, 'gtm', safe['gtm_configured'], safe['enabled'], 'default'),
        'clarity': get_snapshot_state(wid, 'clarity', safe['clarity_configured'], safe['enabled'], preset),
        'gsc': get_snapshot_state(wid, 'gsc', safe['gsc_configured'], safe['enabled'], preset, start_date, end_date),
        'heatmaps': get_clarity_heatmap_links(site),
    })


@api_view(['GET'])
def analytics_dashboard_aggregate_view(request):
    preset, start_date, end_date = _date_params(request)
    return Response(build_analytics_dashboard_aggregate(preset, start_date, end_date))


@api_view(['GET'])
def analytics_ga4_properties_view(request):
    return Response(discover_ga4_properties())


@api_view(['GET'])
def analytics_gtm_containers_view(request):
    discover = str(request.query_params.get('discover', '')).lower() in ('1', 'true', 'yes')
    force = str(request.query_params.get('refresh', '') or request.query_params.get('force', '')).lower() in ('1', 'true', 'yes')
    return Response(discover_gtm_containers(discover=discover, force_refresh=force))


@api_view(['GET'])
def analytics_gsc_properties_view(request):
    return Response(discover_gsc_properties())


@api_view(['GET'])
def analytics_website_ga4_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    preset, start_date, end_date = _date_params(request)
    force = str(request.query_params.get('refresh', '')).lower() in ('1', 'true')
    return Response(fetch_ga4_report(site, preset, start_date, end_date, force_refresh=force))


@api_view(['GET'])
def analytics_ga4_realtime_all_view(request):
    force = str(request.query_params.get('refresh', '')).lower() in ('1', 'true')
    return Response(fetch_all_ga4_realtime(force_refresh=force))


@api_view(['GET'])
def analytics_website_ga4_realtime_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    force = str(request.query_params.get('refresh', '')).lower() in ('1', 'true')
    return Response(fetch_ga4_realtime(site, force_refresh=force))


@api_view(['GET'])
def analytics_website_gtm_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    return Response(fetch_gtm_details(site))


@api_view(['GET'])
def analytics_website_clarity_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    preset, _, _ = _date_params(request)
    return Response(fetch_clarity_metrics(site, preset))


@api_view(['GET'])
def analytics_website_gsc_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    preset, start_date, end_date = _date_params(request)
    return Response(fetch_gsc_report(site, preset, start_date, end_date))


@api_view(['GET'])
def analytics_website_heatmaps_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    return Response(get_clarity_heatmap_links(site))


@api_view(['GET'])
def analytics_website_traffic_sources_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    preset, start_date, end_date = _date_params(request)
    ga4 = fetch_ga4_report(site, preset, start_date, end_date)
    data = ga4.get('data') or {}
    return Response({
        'connected': ga4['connected'],
        'error': ga4['error'],
        'reporting_period': ga4['reporting_period'],
        'organic_traffic': data.get('organic_traffic'),
        'direct_traffic': data.get('direct_traffic'),
        'referral_traffic': data.get('referral_traffic'),
        'traffic_sources': data.get('traffic_sources', []),
    })


@api_view(['GET'])
def analytics_website_visitors_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    preset, start_date, end_date = _date_params(request)
    ga4 = fetch_ga4_report(site, preset, start_date, end_date)
    data = ga4.get('data') or {}
    return Response({
        'connected': ga4['connected'],
        'error': ga4['error'],
        'reporting_period': ga4['reporting_period'],
        'total_users': data.get('total_users'),
        'active_users': data.get('active_users'),
        'new_users': data.get('new_users'),
        'countries': data.get('countries', []),
        'devices': data.get('devices', []),
        'trend': data.get('trend', []),
    })


def _check_manual_sync_allowed(request):
    user = getattr(request, 'user', None)
    if user and user.is_authenticated:
        if user.is_superuser or user.groups.filter(name='Developer').exists():
            return None
        return Response(
            {'detail': 'Developer role required to run manual sync.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    role = request.headers.get('X-User-Role', 'Developer')
    if role != 'Developer':
        return Response(
            {'detail': f'Role "{role}" is read-only. Switch to Developer to run manual sync.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def analytics_website_refresh_view(request, website_id: str):
    denied = _check_manual_sync_allowed(request)
    if denied is not None:
        return denied
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    preset, start_date, end_date = _date_params(request)
    provider = str(request.query_params.get('provider', '')).strip().lower()
    if provider in ('ga4', 'gtm', 'gsc', 'clarity'):
        result_map = {
            'website': sanitize_website_config(site),
            'refreshed_at': timezone.now().isoformat(),
        }
        if provider == 'ga4':
            result_map['ga4'] = fetch_ga4_report(site, preset, start_date, end_date, force_refresh=True)
        elif provider == 'gtm':
            result_map['gtm'] = fetch_gtm_details(site, force_refresh=True)
        elif provider == 'gsc':
            result_map['gsc'] = fetch_gsc_report(site, preset, start_date, end_date, force_refresh=True)
        elif provider == 'clarity':
            result_map['clarity'] = fetch_clarity_metrics(site, preset, force_refresh=True)
        return Response(result_map)
    return Response({
        'website': sanitize_website_config(site),
        'ga4': fetch_ga4_report(site, preset, start_date, end_date, force_refresh=True),
        'gtm': fetch_gtm_details(site, force_refresh=True),
        'clarity': fetch_clarity_metrics(site, preset, force_refresh=True),
        'gsc': fetch_gsc_report(site, preset, start_date, end_date, force_refresh=True),
        'heatmaps': get_clarity_heatmap_links(site),
        'refreshed_at': timezone.now().isoformat(),
    })


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def analytics_refresh_all_view(request):
    denied = _check_manual_sync_allowed(request)
    if denied is not None:
        return denied
    preset, start_date, end_date = _date_params(request)
    include_clarity = str(request.query_params.get('include_clarity', '')).lower() in ('1', 'true')
    res = sync_all_websites_integrations(
        preset=preset,
        start_date=start_date,
        end_date=end_date,
        force_refresh=True,
        include_clarity=include_clarity,
        delay_seconds=0.35,
    )
    return Response(res)


def _provider_conn_state(website_id: int, provider: str, configured: bool, enabled: bool) -> dict:
    if not enabled:
        return {'status': 'Disabled', 'connected': False, 'last_synced': None, 'error': ''}
    if not configured:
        return {'status': 'Not Configured', 'connected': False, 'last_synced': None, 'error': ''}
    snap = get_latest_provider_summary(website_id, provider)
    if not snap:
        return {'status': 'Configured (Pending Sync)', 'connected': False, 'last_synced': None, 'error': ''}
    return {
        'status': snap.status,
        'connected': snap.connected,
        'last_synced': snap.fetched_at.isoformat() if snap.fetched_at else None,
        'error': snap.error_message,
    }


@api_view(['GET'])
def analytics_connections_matrix_view(request):
    """
    Fast PostgreSQL-backed connection & mapping matrix for all 35 websites.
    Reads Website + TrackingConfiguration + latest ExternalAnalyticsSnapshot without blocking.
    """
    sites = get_all_websites()
    oauth_status = get_google_oauth_status()
    rows = []

    for site in sites:
        safe = sanitize_website_config(site)
        wid = site['website_id']
        enabled = safe['enabled']

        ga4_state = _provider_conn_state(wid, 'ga4', safe['ga4_configured'], enabled)
        gtm_state = _provider_conn_state(wid, 'gtm', safe['gtm_configured'], enabled)
        gsc_state = _provider_conn_state(wid, 'gsc', safe['gsc_configured'], enabled)

        clarity_token_set = bool(
            get_clarity_api_token(site.get('clarity_api_token_env', 'CLARITY_API_TOKEN'), slug=site.get('slug', ''))
        )
        clarity_state = _provider_conn_state(wid, 'clarity', safe['clarity_configured'], enabled)
        if safe['clarity_configured'] and not clarity_token_set and clarity_state['status'] == 'Configured (Pending Sync)':
            clarity_state['error'] = 'Clarity API token not configured on server.'

        sync_times = [s['last_synced'] for s in (ga4_state, gtm_state, gsc_state, clarity_state) if s['last_synced']]

        rows.append({
            **safe,
            'slug': site.get('slug', ''),
            'clarity_token_configured': clarity_token_set,
            'ga4': ga4_state,
            'gtm': gtm_state,
            'gsc': gsc_state,
            'clarity': clarity_state,
            'last_synced': max(sync_times) if sync_times else None,
        })

    return Response({
        'google_oauth': oauth_status,
        'total_websites': len(rows),
        'summary': {
            'ga4_connected': sum(1 for r in rows if r['ga4']['status'] == 'Connected'),
            'gtm_connected': sum(1 for r in rows if r['gtm']['status'] == 'Connected'),
            'gsc_connected': sum(1 for r in rows if r['gsc']['status'] == 'Connected'),
            'clarity_connected': sum(1 for r in rows if r['clarity']['status'] == 'Connected'),
            'with_errors': sum(
                1 for r in rows
                if any(r[p]['status'] == 'Error' for p in ('ga4', 'gtm', 'gsc', 'clarity'))
            ),
        },
        'websites': rows,
    })


def _serialize_sync_history(qs, offset: int = 0, limit: int = 50) -> list[dict]:
    return [
        {
            'id': row.id,
            'website_id': row.website_id,
            'domain': row.website.domain,
            'provider': row.provider,
            'date_range_key': row.date_range_key,
            'status': row.status,
            'connected': row.connected,
            'error_message': row.error_message,
            'triggered_by': row.triggered_by,
            'synced_at': row.synced_at.isoformat(),
        }
        for row in qs.select_related('website')[offset : offset + limit]
    ]


@api_view(['GET'])
def analytics_sync_history_view(request):
    provider = request.query_params.get('provider', '').strip().lower()
    status_filter = request.query_params.get('status', '').strip()
    website_id = request.query_params.get('website_id', '').strip()
    try:
        page = max(1, int(request.query_params.get('page', 1)))
        page_size = min(100, max(5, int(request.query_params.get('page_size', 20))))
    except ValueError:
        page, page_size = 1, 20

    qs = IntegrationSyncHistory.objects.all()
    if provider in ('ga4', 'gtm', 'gsc', 'clarity'):
        qs = qs.filter(provider=provider)
    if status_filter in ('Connected', 'Error', 'Not Configured'):
        qs = qs.filter(status=status_filter)
    if website_id.isdigit():
        qs = qs.filter(website_id=int(website_id))

    total = qs.count()
    offset = (page - 1) * page_size
    return Response({
        'page': page,
        'page_size': page_size,
        'total': total,
        'history': _serialize_sync_history(qs, offset=offset, limit=page_size),
    })


@api_view(['GET'])
def analytics_website_sync_history_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    provider = request.query_params.get('provider', '').strip().lower()
    qs = IntegrationSyncHistory.objects.filter(website_id=site['website_id'])
    if provider in ('ga4', 'gtm', 'gsc', 'clarity'):
        qs = qs.filter(provider=provider)
    return Response({
        'website_id': site['website_id'],
        'domain': site['domain'],
        'history': _serialize_sync_history(qs, offset=0, limit=50),
    })


def _check_registered_scheduler_tasks() -> dict:
    """Safely check whether WebTracker-Sync-* tasks (Windows) or systemd timers (Linux) are registered."""
    tasks = []
    if os.name == 'nt':
        for name in (
            'WebTracker-Sync-GA4',
            'WebTracker-Sync-GTM',
            'WebTracker-Sync-GSC',
            'WebTracker-Sync-Clarity',
        ):
            try:
                proc = subprocess.run(
                    ['schtasks', '/Query', '/TN', name],
                    capture_output=True,
                    text=True,
                    timeout=2,
                )
                if proc.returncode == 0:
                    tasks.append({'name': name, 'registered': True})
            except Exception:
                pass
    else:
        for unit in ('honeywebtracker-sync.timer', 'honeywebtracker-uptime.timer'):
            registered = False
            try:
                proc = subprocess.run(
                    ['systemctl', 'is-enabled', unit],
                    capture_output=True,
                    text=True,
                    timeout=2,
                )
                if proc.returncode == 0 and proc.stdout.strip() in ('enabled', 'static', 'indirect'):
                    registered = True
            except Exception:
                pass
            if not registered and os.path.exists(f'/etc/systemd/system/timers.target.wants/{unit}'):
                registered = True
            if registered:
                tasks.append({'name': unit, 'registered': True})
    return {
        'registered': len(tasks) > 0,
        'registered_count': len(tasks),
        'tasks': tasks,
        'cadence': {
            'ga4': 'Every 6 hours',
            'gtm': 'Every 12 hours',
            'gsc': 'Every 12 hours',
            'clarity': 'Once daily (configured sites only)',
        },
    }


@api_view(['GET'])
def analytics_monitoring_view(request):
    """
    PostgreSQL-only Integration Monitoring endpoint (zero external API calls, zero N+1 queries).
    """
    sites = get_all_websites()

    # 1. Single query for latest ExternalAnalyticsSnapshot per (website_id, provider)
    latest_snaps: dict[tuple[int, str], ExternalAnalyticsSnapshot] = {}
    for snap in ExternalAnalyticsSnapshot.objects.order_by('website_id', 'provider', '-fetched_at'):
        key = (snap.website_id, snap.provider)
        if key not in latest_snaps:
            latest_snaps[key] = snap

    # 2. Single aggregated query for IntegrationSyncHistory stats
    hist_agg = IntegrationSyncHistory.objects.aggregate(
        total_success=Count('id', filter=Q(connected=True)),
        total_failures=Count('id', filter=Q(connected=False)),
    )
    last_sched = (
        IntegrationSyncHistory.objects.filter(triggered_by__in=['scheduler', 'systemd-timer'])
        .order_by('-synced_at')
        .values('provider', 'status', 'synced_at', 'website__domain')
        .first()
    )

    provider_stats = {
        p: {
            'connected': 0,
            'failed': 0,
            'not_configured': 0,
            'never_synced': 0,
            'last_successful_sync': None,
            'recent_error': '',
            'recent_error_domain': '',
        }
        for p in ('ga4', 'gtm', 'gsc', 'clarity')
    }

    rows = []
    for site in sites:
        safe = sanitize_website_config(site)
        wid = site['website_id']
        providers_out = {}
        sync_times = []
        last_result = None

        for p, cfg_flag in (
            ('ga4', safe['ga4_configured']),
            ('gtm', safe['gtm_configured']),
            ('gsc', safe['gsc_configured']),
            ('clarity', safe['clarity_configured']),
        ):
            if not cfg_flag:
                providers_out[p] = {'status': 'Not Configured', 'connected': False, 'last_synced': None, 'error': ''}
                provider_stats[p]['not_configured'] += 1
                continue

            snap = latest_snaps.get((wid, p))
            if not snap:
                providers_out[p] = {'status': 'Never Synced', 'connected': False, 'last_synced': None, 'error': ''}
                provider_stats[p]['never_synced'] += 1
                continue

            ts = snap.fetched_at.isoformat() if snap.fetched_at else None
            if snap.connected:
                st = 'Connected'
                provider_stats[p]['connected'] += 1
                if ts:
                    sync_times.append(ts)
                    cur_best = provider_stats[p]['last_successful_sync']
                    if not cur_best or ts > cur_best:
                        provider_stats[p]['last_successful_sync'] = ts
            else:
                st = 'Error'
                provider_stats[p]['failed'] += 1
                if snap.error_message and not provider_stats[p]['recent_error']:
                    provider_stats[p]['recent_error'] = snap.error_message
                    provider_stats[p]['recent_error_domain'] = safe['domain']

            providers_out[p] = {
                'status': st,
                'connected': snap.connected,
                'last_synced': ts,
                'error': snap.error_message,
            }
            if not last_result or (ts and ts > (last_result.get('at') or '')):
                last_result = {'provider': p, 'status': st, 'at': ts}

        rows.append({
            **safe,
            'tracking_enabled': bool(site.get('tracking_enabled', False)),
            'ga4': providers_out['ga4'],
            'gtm': providers_out['gtm'],
            'gsc': providers_out['gsc'],
            'clarity': providers_out['clarity'],
            'clarity_metrics': (
                ((latest_snaps.get((wid, 'clarity')).payload or {}).get('data') or {}).get('summary')
                if latest_snaps.get((wid, 'clarity')) and latest_snaps.get((wid, 'clarity')).connected
                else None
            ),
            'clarity_quota': (
                {
                    'used': ((latest_snaps.get((wid, 'clarity')).payload or {}).get('data') or {}).get('daily_requests_used'),
                    'limit': ((latest_snaps.get((wid, 'clarity')).payload or {}).get('data') or {}).get('daily_requests_limit', 10),
                }
                if latest_snaps.get((wid, 'clarity')) and isinstance((latest_snaps.get((wid, 'clarity')).payload or {}).get('data'), dict)
                else None
            ),
            'last_successful_sync': max(sync_times) if sync_times else None,
            'last_result': last_result,
        })

    return Response({
        'summary': {
            'total_websites': len(rows),
            'ga4_connected': provider_stats['ga4']['connected'],
            'gtm_connected': provider_stats['gtm']['connected'],
            'gsc_connected': provider_stats['gsc']['connected'],
            'clarity_configured': sum(1 for r in rows if r['clarity_configured']),
            'successful_syncs': hist_agg['total_success'] or 0,
            'recent_failures': hist_agg['total_failures'] or 0,
        },
        'providers': provider_stats,
        'scheduler': {
            **_check_registered_scheduler_tasks(),
            'last_scheduler_sync': (
                {
                    'provider': last_sched['provider'],
                    'status': last_sched['status'],
                    'domain': last_sched['website__domain'],
                    'synced_at': last_sched['synced_at'].isoformat(),
                }
                if last_sched
                else None
            ),
        },
        'websites': rows,
    })
