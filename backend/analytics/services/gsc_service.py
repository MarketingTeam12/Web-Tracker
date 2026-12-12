from datetime import date, timedelta
from typing import Any
from urllib.parse import quote
from django.core.cache import cache
from django.utils import timezone
from googleapiclient.discovery import build
from ..utils.authentication import get_google_credentials
from ..utils.error_handler import build_service_status
from .snapshot_service import get_snapshot, run_with_retry, save_snapshot


def discover_gsc_properties() -> dict[str, Any]:
    """List all Google Search Console properties and permission levels for the connected Google account."""
    creds, auth_err = get_google_credentials()
    if auth_err or not creds:
        return {
            'connected': False,
            'error': auth_err or 'Google credentials unavailable.',
            'properties': [],
        }
    try:
        service = build('searchconsole', 'v1', credentials=creds, cache_discovery=False)
        entries = run_with_retry(lambda: service.sites().list().execute()).get('siteEntry', [])
        properties = [
            {
                'site_url': e.get('siteUrl', ''),
                'permission_level': e.get('permissionLevel', ''),
            }
            for e in entries
        ]
        return {
            'connected': True,
            'error': '',
            'count': len(properties),
            'properties': properties,
        }
    except Exception as exc:
        return {
            'connected': False,
            'error': f'GSC discovery error: {exc}',
            'properties': [],
        }


def _resolve_gsc_dates(preset: str, start_date: str = '', end_date: str = '') -> tuple[str, str, str]:
    today = date.today()
    if preset == 'today':
        s = today.isoformat()
        return s, s, f'{s} (Today)'
    if preset == 'yesterday':
        y = (today - timedelta(days=1)).isoformat()
        return y, y, f'{y} (Yesterday)'
    if preset == '7d':
        return (today - timedelta(days=7)).isoformat(), today.isoformat(), 'Last 7 Days'
    if preset == '90d':
        return (today - timedelta(days=90)).isoformat(), today.isoformat(), 'Last 90 Days'
    if preset == 'month':
        first_day = today.replace(day=1).isoformat()
        return first_day, today.isoformat(), f'{first_day} to {today.isoformat()} (This Month)'
    if preset == 'custom' and start_date and end_date:
        return start_date, end_date, f'{start_date} to {end_date}'
    return (today - timedelta(days=30)).isoformat(), today.isoformat(), 'Last 30 Days'


def fetch_gsc_report(
    website: dict[str, Any],
    preset: str = '30d',
    start_date: str = '',
    end_date: str = '',
    force_refresh: bool = False,
) -> dict[str, Any]:
    site_url = str(website.get('gsc_site_url', '')).strip()
    if not site_url:
        return build_service_status(
            configured=False,
            connected=False,
            error='Google Search Console site URL (gsc_site_url) is not configured in analytics_websites.json.',
        )

    gsc_console_url = f'https://search.google.com/search-console?resource_id={quote(site_url, safe="")}'
    creds, auth_err = get_google_credentials()
    if auth_err or not creds:
        return build_service_status(
            configured=True,
            connected=False,
            error=auth_err or 'Google credentials unavailable.',
            data={'site_url': site_url, 'gsc_url': gsc_console_url},
        )

    gsc_start, gsc_end, period_label = _resolve_gsc_dates(preset, start_date, end_date)
    cache_key = f'analytics:gsc:{website["website_id"]}:{gsc_start}:{gsc_end}'
    if not force_refresh:
        cached = cache.get(cache_key)
        if cached:
            return cached
        snap = get_snapshot(website['website_id'], 'gsc', preset, start_date, end_date)
        if snap:
            cache.set(cache_key, snap, timeout=600)
            return snap

    try:
        service = build('searchconsole', 'v1', credentials=creds, cache_discovery=False)

        # 1. Summary totals
        summary_resp = run_with_retry(
            lambda: service.searchanalytics().query(
                siteUrl=site_url,
                body={'startDate': gsc_start, 'endDate': gsc_end},
            ).execute()
        )
        summary_rows = summary_resp.get('rows', [])
        clicks = int(sum(r.get('clicks', 0) for r in summary_rows))
        impressions = int(sum(r.get('impressions', 0) for r in summary_rows))
        ctr = round((clicks / impressions) * 100, 2) if impressions > 0 else 0.0
        avg_pos = (
            round(sum(r.get('position', 0) for r in summary_rows) / len(summary_rows), 1)
            if summary_rows
            else 0.0
        )

        # 2. Top queries
        q_resp = service.searchanalytics().query(
            siteUrl=site_url,
            body={'startDate': gsc_start, 'endDate': gsc_end, 'dimensions': ['query'], 'rowLimit': 10},
        ).execute()
        top_queries = [
            {
                'query': r['keys'][0],
                'clicks': int(r.get('clicks', 0)),
                'impressions': int(r.get('impressions', 0)),
                'ctr': round(r.get('ctr', 0) * 100, 2),
                'position': round(r.get('position', 0), 1),
            }
            for r in q_resp.get('rows', [])
        ]

        # 3. Top pages
        p_resp = service.searchanalytics().query(
            siteUrl=site_url,
            body={'startDate': gsc_start, 'endDate': gsc_end, 'dimensions': ['page'], 'rowLimit': 10},
        ).execute()
        top_pages = [
            {
                'page': r['keys'][0],
                'clicks': int(r.get('clicks', 0)),
                'impressions': int(r.get('impressions', 0)),
                'ctr': round(r.get('ctr', 0) * 100, 2),
                'position': round(r.get('position', 0), 1),
            }
            for r in p_resp.get('rows', [])
        ]

        # 4. Daily trend
        d_resp = service.searchanalytics().query(
            siteUrl=site_url,
            body={'startDate': gsc_start, 'endDate': gsc_end, 'dimensions': ['date'], 'rowLimit': 92},
        ).execute()
        trend = sorted(
            [
                {
                    'date': r['keys'][0],
                    'clicks': int(r.get('clicks', 0)),
                    'impressions': int(r.get('impressions', 0)),
                }
                for r in d_resp.get('rows', [])
            ],
            key=lambda x: x['date'],
        )

        # 5. Country performance
        c_resp = service.searchanalytics().query(
            siteUrl=site_url,
            body={'startDate': gsc_start, 'endDate': gsc_end, 'dimensions': ['country'], 'rowLimit': 10},
        ).execute()
        countries = [
            {
                'country': r['keys'][0],
                'clicks': int(r.get('clicks', 0)),
                'impressions': int(r.get('impressions', 0)),
                'ctr': round(r.get('ctr', 0) * 100, 2),
                'position': round(r.get('position', 0), 1),
            }
            for r in c_resp.get('rows', [])
        ]

        # 6. Device performance
        dev_resp = service.searchanalytics().query(
            siteUrl=site_url,
            body={'startDate': gsc_start, 'endDate': gsc_end, 'dimensions': ['device'], 'rowLimit': 5},
        ).execute()
        devices = [
            {
                'device': r['keys'][0],
                'clicks': int(r.get('clicks', 0)),
                'impressions': int(r.get('impressions', 0)),
                'ctr': round(r.get('ctr', 0) * 100, 2),
                'position': round(r.get('position', 0), 1),
            }
            for r in dev_resp.get('rows', [])
        ]

        # 7. Sitemaps
        sitemaps: list[dict[str, Any]] = []
        try:
            sm_resp = service.sitemaps().list(siteUrl=site_url).execute()
            sitemaps = [
                {
                    'path': sm.get('path', ''),
                    'last_submitted': sm.get('lastSubmitted', ''),
                    'is_pending': bool(sm.get('isPending', False)),
                    'errors': int(sm.get('errors', 0) or 0),
                    'warnings': int(sm.get('warnings', 0) or 0),
                }
                for sm in sm_resp.get('sitemap', [])
            ]
        except Exception:
            sitemaps = []

        # 8. URL Inspection (homepage, non-fabricated)
        url_inspection: dict[str, Any] = {'status': 'Unavailable'}
        domain = str(website.get('domain', '')).strip()
        inspect_url = str(website.get('url', '')).strip() or (f'https://{domain}/' if domain else '')
        if inspect_url:
            try:
                insp = service.urlInspection().index().inspect(
                    body={'inspectionUrl': inspect_url, 'siteUrl': site_url}
                ).execute()
                idx_res = (insp.get('inspectionResult') or {}).get('indexStatusResult') or {}
                url_inspection = {
                    'inspected_url': inspect_url,
                    'verdict': idx_res.get('verdict', 'VERDICT_UNSPECIFIED'),
                    'coverage_state': idx_res.get('coverageState', ''),
                    'indexing_state': idx_res.get('indexingState', ''),
                    'last_crawl_time': idx_res.get('lastCrawlTime', ''),
                    'google_canonical': idx_res.get('googleCanonical', ''),
                }
            except Exception as insp_exc:
                url_inspection = {
                    'inspected_url': inspect_url,
                    'status': 'Unavailable',
                    'error': str(insp_exc),
                }

        payload = build_service_status(
            configured=True,
            connected=True,
            last_fetched=timezone.now().isoformat(),
            reporting_period=period_label,
            data={
                'site_url': site_url,
                'gsc_url': gsc_console_url,
                'clicks': clicks,
                'impressions': impressions,
                'ctr': ctr,
                'avg_position': avg_pos,
                'top_queries': top_queries,
                'top_pages': top_pages,
                'countries': countries,
                'devices': devices,
                'sitemaps': sitemaps,
                'url_inspection': url_inspection,
                'trend': trend,
            },
        )
        cache.set(cache_key, payload, timeout=600)
        save_snapshot(website['website_id'], 'gsc', payload, preset, start_date, end_date)
        return payload
    except Exception as exc:
        err_payload = build_service_status(
            configured=True,
            connected=False,
            error=f'Google Search Console API error: {exc}',
            reporting_period=period_label,
            data={'site_url': site_url, 'gsc_url': gsc_console_url},
        )
        save_snapshot(website['website_id'], 'gsc', err_payload, preset, start_date, end_date)
        return err_payload
