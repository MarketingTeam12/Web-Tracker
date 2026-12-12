from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import Any
from django.core.cache import cache
from django.utils import timezone
from google.analytics.admin_v1beta import AnalyticsAdminServiceClient
from google.analytics.admin_v1beta.types import ListAccountSummariesRequest
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import DateRange, Dimension, Metric, RunRealtimeReportRequest, RunReportRequest
from ..utils.authentication import get_google_credentials
from ..utils.error_handler import build_service_status
from .snapshot_service import get_snapshot, run_with_retry, save_snapshot


def discover_ga4_properties() -> dict[str, Any]:
    """List all GA4 accounts and properties accessible to the connected Google account."""
    creds, auth_err = get_google_credentials()
    if auth_err or not creds:
        return {
            'connected': False,
            'error': auth_err or 'Google credentials unavailable.',
            'properties': [],
        }

    try:
        admin_client = AnalyticsAdminServiceClient(credentials=creds)
        properties: list[dict[str, str]] = []
        for acc in run_with_retry(lambda: list(admin_client.list_account_summaries(ListAccountSummariesRequest()))):
            account_id = acc.account.split('/')[-1]
            account_name = (acc.display_name or '').strip()
            for prop in acc.property_summaries:
                prop_resource = prop.property
                prop_id = prop_resource.split('/')[-1]
                prop_name = (prop.display_name or '').strip()
                properties.append({
                    'account_name': account_name,
                    'account_id': account_id,
                    'property_name': prop_resource,
                    'property_id': prop_id,
                    'display_name': prop_name,
                })
        return {
            'connected': True,
            'error': '',
            'count': len(properties),
            'properties': properties,
        }
    except Exception as exc:
        return {
            'connected': False,
            'error': f'GA4 Admin API error: {exc}',
            'properties': [],
        }


def resolve_date_range(preset: str, start_date: str = '', end_date: str = '') -> tuple[str, str, str]:
    today = date.today()
    if preset == 'today':
        return 'today', 'today', f'{today.isoformat()} (Today)'
    if preset == 'yesterday':
        y = (today - timedelta(days=1)).isoformat()
        return 'yesterday', 'yesterday', f'{y} (Yesterday)'
    if preset == '7d':
        return '7daysAgo', 'today', 'Last 7 Days'
    if preset == '90d':
        return '90daysAgo', 'today', 'Last 90 Days'
    if preset == 'month':
        first_day = today.replace(day=1).isoformat()
        return first_day, 'today', f'{first_day} to {today.isoformat()} (This Month)'
    if preset == 'custom' and start_date and end_date:
        return start_date, end_date, f'{start_date} to {end_date}'
    return '30daysAgo', 'today', 'Last 30 Days'


def fetch_ga4_realtime(website: dict[str, Any], force_refresh: bool = False) -> dict[str, Any]:
    """Fetch live active users and top realtime pages/countries via GA4 runRealtimeReport."""
    property_id = str(website.get('ga4_property_id', '')).strip()
    if not property_id:
        return build_service_status(
            configured=False,
            connected=False,
            error='GA4 Property ID is not configured for this website.',
        )

    cache_key = f'analytics:ga4:realtime:{website["website_id"]}'
    if not force_refresh:
        cached = cache.get(cache_key)
        if cached:
            return cached

    creds, auth_err = get_google_credentials()
    if auth_err or not creds:
        return build_service_status(
            configured=True,
            connected=False,
            error=auth_err or 'Google credentials unavailable.',
            data={'property_id': property_id},
        )

    try:
        client = BetaAnalyticsDataClient(credentials=creds)
        prop_name = f'properties/{property_id}'

        rt_summary = run_with_retry(
            lambda: client.run_realtime_report(
                RunRealtimeReportRequest(
                    property=prop_name,
                    metrics=[Metric(name='activeUsers'), Metric(name='screenPageViews'), Metric(name='eventCount')],
                ),
                timeout=10,
            )
        )
        vals = rt_summary.rows[0].metric_values if rt_summary.rows else []
        active_users = int(float(vals[0].value)) if len(vals) > 0 else 0
        realtime_views = int(float(vals[1].value)) if len(vals) > 1 else 0
        realtime_events = int(float(vals[2].value)) if len(vals) > 2 else 0

        rt_pages_resp = client.run_realtime_report(
            RunRealtimeReportRequest(
                property=prop_name,
                dimensions=[Dimension(name='unifiedScreenName')],
                metrics=[Metric(name='activeUsers')],
                limit=5,
            ),
            timeout=10,
        )
        top_realtime_pages = [
            {
                'page': r.dimension_values[0].value,
                'active_users': int(float(r.metric_values[0].value)),
            }
            for r in rt_pages_resp.rows
        ]

        payload = build_service_status(
            configured=True,
            connected=True,
            last_fetched=timezone.now().isoformat(),
            reporting_period='Realtime (last 30 minutes)',
            data={
                'property_id': property_id,
                'active_users': active_users,
                'screen_page_views': realtime_views,
                'event_count': realtime_events,
                'top_pages': top_realtime_pages,
            },
        )
        cache.set(cache_key, payload, timeout=45)
        return payload
    except Exception as exc:
        return build_service_status(
            configured=True,
            connected=False,
            error=f'GA4 Realtime API error: {exc}',
            data={'property_id': property_id},
        )


def fetch_all_ga4_realtime(force_refresh: bool = False) -> dict[str, Any]:
    """Fetch live GA4 active users across all GA4-configured websites with a 60s cache."""
    from .website_config_service import get_all_websites

    cache_key = 'analytics:ga4:realtime:all'
    if not force_refresh:
        cached = cache.get(cache_key)
        if cached:
            return cached

    sites = get_all_websites()

    def _one(site: dict[str, Any]) -> dict[str, Any]:
        pid = str(site.get('ga4_property_id', '')).strip()
        if not pid:
            return {
                'website_id': site['website_id'],
                'domain': site['domain'],
                'property_id': '',
                'configured': False,
                'connected': False,
                'active_users': None,
                'error': '',
            }
        res = fetch_ga4_realtime(site, force_refresh=force_refresh)
        data = res.get('data') or {}
        return {
            'website_id': site['website_id'],
            'domain': site['domain'],
            'property_id': pid,
            'configured': True,
            'connected': bool(res.get('connected')),
            'active_users': data.get('active_users') if res.get('connected') else None,
            'error': res.get('error', ''),
        }

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(_one, sites))

    total_active = sum(r['active_users'] for r in rows if isinstance(r.get('active_users'), int))
    payload = {
        'total_websites': len(rows),
        'configured_websites': sum(1 for r in rows if r['configured']),
        'connected_websites': sum(1 for r in rows if r['connected']),
        'total_active_users': total_active,
        'fetched_at': timezone.now().isoformat(),
        'websites': rows,
    }
    cache.set(cache_key, payload, timeout=60)
    return payload


def fetch_ga4_report(
    website: dict[str, Any],
    preset: str = '30d',
    start_date: str = '',
    end_date: str = '',
    force_refresh: bool = False,
) -> dict[str, Any]:
    property_id = str(website.get('ga4_property_id', '')).strip()
    if not property_id:
        return build_service_status(
            configured=False,
            connected=False,
            error='GA4 Property ID is not configured for this website.',
        )

    creds, auth_err = get_google_credentials()
    ga4_url = f'https://analytics.google.com/analytics/web/#/p{property_id}/reports/intelligenthome'
    if auth_err or not creds:
        return build_service_status(
            configured=True,
            connected=False,
            error=auth_err or 'Google credentials unavailable.',
            data={
                'property_id': property_id,
                'measurement_id': website.get('ga4_measurement_id', ''),
                'ga4_url': ga4_url,
            },
        )

    ga_start, ga_end, period_label = resolve_date_range(preset, start_date, end_date)
    cache_key = f'analytics:ga4:{website["website_id"]}:{ga_start}:{ga_end}'
    if not force_refresh:
        cached = cache.get(cache_key)
        if cached:
            return cached
        snap = get_snapshot(website['website_id'], 'ga4', preset, start_date, end_date)
        if snap:
            cache.set(cache_key, snap, timeout=300)
            return snap

    try:
        client = BetaAnalyticsDataClient(credentials=creds)
        prop_name = f'properties/{property_id}'

        # 1. Core overview metrics
        summary_req = RunReportRequest(
            property=prop_name,
            date_ranges=[DateRange(start_date=ga_start, end_date=ga_end)],
            metrics=[
                Metric(name='totalUsers'),
                Metric(name='activeUsers'),
                Metric(name='newUsers'),
                Metric(name='sessions'),
                Metric(name='screenPageViews'),
                Metric(name='engagementRate'),
                Metric(name='averageSessionDuration'),
                Metric(name='eventCount'),
                Metric(name='keyEvents'),
            ],
        )
        summary_resp = run_with_retry(lambda: client.run_report(summary_req, timeout=15))
        vals = summary_resp.rows[0].metric_values if summary_resp.rows else []
        def _num(idx: int, as_float: bool = False):
            if idx >= len(vals):
                return 0.0 if as_float else 0
            return float(vals[idx].value) if as_float else int(float(vals[idx].value))

        # 2. Realtime active users
        realtime_active = 0
        try:
            rt_req = RunRealtimeReportRequest(
                property=prop_name,
                metrics=[Metric(name='activeUsers')],
            )
            rt_resp = client.run_realtime_report(rt_req, timeout=10)
            if rt_resp.rows:
                realtime_active = int(float(rt_resp.rows[0].metric_values[0].value))
        except Exception:
            realtime_active = _num(1)

        # 3. Traffic channels (Organic, Direct, Referral, etc.)
        channel_req = RunReportRequest(
            property=prop_name,
            date_ranges=[DateRange(start_date=ga_start, end_date=ga_end)],
            dimensions=[Dimension(name='sessionDefaultChannelGroup')],
            metrics=[Metric(name='sessions'), Metric(name='totalUsers')],
            limit=10,
        )
        channel_resp = client.run_report(channel_req, timeout=15)
        traffic_sources = [
            {
                'channel': row.dimension_values[0].value,
                'sessions': int(float(row.metric_values[0].value)),
                'users': int(float(row.metric_values[1].value)),
            }
            for row in channel_resp.rows
        ]
        organic_sessions = sum(
            s['sessions'] for s in traffic_sources if 'organic' in s['channel'].lower()
        )
        direct_sessions = sum(
            s['sessions'] for s in traffic_sources if 'direct' in s['channel'].lower()
        )
        referral_sessions = sum(
            s['sessions'] for s in traffic_sources if 'referral' in s['channel'].lower()
        )

        # 4. Country breakdown
        country_req = RunReportRequest(
            property=prop_name,
            date_ranges=[DateRange(start_date=ga_start, end_date=ga_end)],
            dimensions=[Dimension(name='country')],
            metrics=[Metric(name='totalUsers')],
            limit=10,
        )
        country_resp = client.run_report(country_req, timeout=15)
        countries = [
            {'country': r.dimension_values[0].value, 'users': int(float(r.metric_values[0].value))}
            for r in country_resp.rows
        ]

        # 5. Device breakdown
        device_req = RunReportRequest(
            property=prop_name,
            date_ranges=[DateRange(start_date=ga_start, end_date=ga_end)],
            dimensions=[Dimension(name='deviceCategory')],
            metrics=[Metric(name='totalUsers')],
            limit=10,
        )
        device_resp = client.run_report(device_req, timeout=15)
        devices = [
            {'device': r.dimension_values[0].value, 'users': int(float(r.metric_values[0].value))}
            for r in device_resp.rows
        ]

        # 6. Landing pages
        lp_req = RunReportRequest(
            property=prop_name,
            date_ranges=[DateRange(start_date=ga_start, end_date=ga_end)],
            dimensions=[Dimension(name='landingPagePlusQueryString')],
            metrics=[Metric(name='sessions'), Metric(name='screenPageViews')],
            limit=10,
        )
        lp_resp = client.run_report(lp_req, timeout=15)
        landing_pages = [
            {
                'page': r.dimension_values[0].value,
                'sessions': int(float(r.metric_values[0].value)),
                'page_views': int(float(r.metric_values[1].value)),
            }
            for r in lp_resp.rows
        ]

        # 6b. Top pages (pagePath)
        pages_req = RunReportRequest(
            property=prop_name,
            date_ranges=[DateRange(start_date=ga_start, end_date=ga_end)],
            dimensions=[Dimension(name='pagePath')],
            metrics=[Metric(name='screenPageViews'), Metric(name='totalUsers'), Metric(name='sessions')],
            limit=10,
        )
        pages_resp = client.run_report(pages_req, timeout=15)
        top_pages = [
            {
                'page': r.dimension_values[0].value,
                'page_views': int(float(r.metric_values[0].value)),
                'users': int(float(r.metric_values[1].value)),
                'sessions': int(float(r.metric_values[2].value)),
            }
            for r in pages_resp.rows
        ]

        # 6c. Events breakdown (eventName)
        events_req = RunReportRequest(
            property=prop_name,
            date_ranges=[DateRange(start_date=ga_start, end_date=ga_end)],
            dimensions=[Dimension(name='eventName')],
            metrics=[Metric(name='eventCount'), Metric(name='totalUsers')],
            limit=12,
        )
        events_resp = client.run_report(events_req, timeout=15)
        events = [
            {
                'event_name': r.dimension_values[0].value,
                'event_count': int(float(r.metric_values[0].value)),
                'users': int(float(r.metric_values[1].value)),
            }
            for r in events_resp.rows
        ]

        # 7. Daily trend
        trend_req = RunReportRequest(
            property=prop_name,
            date_ranges=[DateRange(start_date=ga_start, end_date=ga_end)],
            dimensions=[Dimension(name='date')],
            metrics=[Metric(name='totalUsers'), Metric(name='screenPageViews')],
            limit=92,
        )
        trend_resp = client.run_report(trend_req, timeout=15)
        trend = sorted(
            [
                {
                    'date': r.dimension_values[0].value,
                    'users': int(float(r.metric_values[0].value)),
                    'page_views': int(float(r.metric_values[1].value)),
                }
                for r in trend_resp.rows
            ],
            key=lambda x: x['date'],
        )

        payload = build_service_status(
            configured=True,
            connected=True,
            last_fetched=timezone.now().isoformat(),
            reporting_period=period_label,
            data={
                'property_id': property_id,
                'measurement_id': website.get('ga4_measurement_id', ''),
                'date_range': {'preset': preset, 'start_date': ga_start, 'end_date': ga_end},
                'metrics': [
                    'totalUsers',
                    'activeUsers',
                    'newUsers',
                    'sessions',
                    'screenPageViews',
                    'engagementRate',
                    'averageSessionDuration',
                    'eventCount',
                    'keyEvents',
                ],
                'dimensions': [
                    'date',
                    'country',
                    'deviceCategory',
                    'sessionDefaultChannelGroup',
                    'pagePath',
                    'landingPagePlusQueryString',
                    'eventName',
                ],
                'total_users': _num(0),
                'active_users': realtime_active,
                'new_users': _num(2),
                'sessions': _num(3),
                'page_views': _num(4),
                'engagement_rate': round(_num(5, True) * 100, 2),
                'avg_engagement_time_sec': round(_num(6, True), 1),
                'event_count': _num(7),
                'key_events': _num(8),
                'conversions': _num(8),
                'organic_traffic': organic_sessions,
                'direct_traffic': direct_sessions,
                'referral_traffic': referral_sessions,
                'traffic_sources': traffic_sources,
                'countries': countries,
                'devices': devices,
                'top_pages': top_pages,
                'landing_pages': landing_pages,
                'events': events,
                'trend': trend,
            },
        )
        cache.set(cache_key, payload, timeout=300)
        save_snapshot(website['website_id'], 'ga4', payload, preset, start_date, end_date)
        return payload
    except Exception as exc:
        err_payload = build_service_status(
            configured=True,
            connected=False,
            error=f'GA4 API error: {exc}',
            reporting_period=period_label,
        )
        save_snapshot(website['website_id'], 'ga4', err_payload, preset, start_date, end_date)
        return err_payload
