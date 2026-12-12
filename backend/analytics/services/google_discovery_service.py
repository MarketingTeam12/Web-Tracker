import time
from typing import Any
from urllib.parse import urlparse
from google.analytics.admin_v1beta import AnalyticsAdminServiceClient
from google.analytics.admin_v1beta.types import ListAccountSummariesRequest, ListDataStreamsRequest
from googleapiclient.discovery import build
from tracker.models import TrackingConfiguration, Website
from ..utils.authentication import get_google_credentials
from .snapshot_service import run_with_retry


def _normalize_host(raw: str) -> str:
    val = (raw or '').strip().lower()
    if not val:
        return ''
    if val.startswith('sc-domain:'):
        val = val.split('sc-domain:', 1)[1]
    elif '://' in val:
        val = urlparse(val).hostname or val
    else:
        val = val.split('/', 1)[0]
    if val.startswith('www.'):
        val = val[4:]
    return val.strip('.')


def discover_google_properties(apply_changes: bool = False) -> dict[str, Any]:
    """
    Query GA4 Admin API, GTM API, and Search Console API using the configured
    Google credentials and match properties to the 35 PostgreSQL websites.
    """
    creds, auth_err = get_google_credentials()
    if auth_err or not creds:
        return {
            'connected': False,
            'error': auth_err or 'Google credentials unavailable.',
            'ga4_discovered': 0,
            'gtm_discovered': 0,
            'gsc_discovered': 0,
            'matched_websites': [],
        }

    ga4_by_host: dict[str, dict[str, str]] = {}
    gtm_by_host: dict[str, dict[str, str]] = {}
    gsc_by_host: dict[str, str] = {}
    errors: list[str] = []

    # 1. GA4 Admin API (Properties + Web Data Streams -> Measurement IDs)
    try:
        admin_client = AnalyticsAdminServiceClient(credentials=creds)
        for acc_summary in admin_client.list_account_summaries(ListAccountSummariesRequest()):
            for prop_summary in acc_summary.property_summaries:
                prop_resource = prop_summary.property  # e.g. properties/123456
                prop_id = prop_resource.split('/')[-1]
                try:
                    streams = admin_client.list_data_streams(
                        ListDataStreamsRequest(parent=prop_resource)
                    )
                    for stream in streams:
                        web_data = getattr(stream, 'web_stream_data', None)
                        if web_data and web_data.default_uri:
                            host = _normalize_host(web_data.default_uri)
                            if host:
                                ga4_by_host[host] = {
                                    'ga4_property_id': prop_id,
                                    'ga4_measurement_id': web_data.measurement_id or '',
                                    'display_name': prop_summary.display_name,
                                }
                except Exception as exc:
                    errors.append(f'GA4 streams ({prop_id}): {exc}')
    except Exception as exc:
        errors.append(f'GA4 Admin API error: {exc}')

    # 2. Google Tag Manager API (Accounts + Containers)
    try:
        gtm_service = build('tagmanager', 'v2', credentials=creds, cache_discovery=False)
        accounts = gtm_service.accounts().list().execute().get('account', [])
        for idx, acc in enumerate(accounts):
            acc_id = acc.get('accountId', '')
            containers = (
                run_with_retry(
                    lambda a_path=acc['path']: gtm_service.accounts().containers().list(parent=a_path).execute()
                ).get('container', [])
            )
            for cont in containers:
                public_id = cont.get('publicId', '')
                domains = cont.get('domainName') or []
                for dom in domains:
                    host = _normalize_host(dom)
                    if host:
                        gtm_by_host[host] = {
                            'gtm_account_id': acc_id,
                            'gtm_container_id': public_id,
                            'container_name': cont.get('name', ''),
                        }
            if idx < len(accounts) - 1:
                time.sleep(0.45)
    except Exception as exc:
        errors.append(f'GTM API error: {exc}')

    # 3. Google Search Console API (Verified Sites)
    try:
        gsc_service = build('searchconsole', 'v1', credentials=creds, cache_discovery=False)
        site_entries = gsc_service.sites().list().execute().get('siteEntry', [])
        for entry in site_entries:
            site_url = entry.get('siteUrl', '')
            host = _normalize_host(site_url)
            if host:
                # Prefer sc-domain: or https:// over http://
                existing = gsc_by_host.get(host)
                if not existing or site_url.startswith('sc-domain:') or (
                    site_url.startswith('https://') and not existing.startswith('sc-domain:')
                ):
                    gsc_by_host[host] = site_url
    except Exception as exc:
        errors.append(f'Search Console API error: {exc}')

    # 4. Match against PostgreSQL Website + TrackingConfiguration
    matched_websites = []
    updated_count = 0

    for site in Website.objects.all().order_by('id'):
        host = _normalize_host(site.domain)
        cfg, _ = TrackingConfiguration.objects.get_or_create(website=site)
        ga4_match = ga4_by_host.get(host)
        gtm_match = gtm_by_host.get(host)
        gsc_match = gsc_by_host.get(host)

        changed = []
        if apply_changes:
            if ga4_match:
                if ga4_match['ga4_property_id'] and cfg.ga4_property_id != ga4_match['ga4_property_id']:
                    cfg.ga4_property_id = ga4_match['ga4_property_id']
                    changed.append('ga4_property_id')
                if ga4_match['ga4_measurement_id'] and cfg.ga4_measurement_id != ga4_match['ga4_measurement_id']:
                    cfg.ga4_measurement_id = ga4_match['ga4_measurement_id']
                    changed.append('ga4_measurement_id')
            if gtm_match:
                if gtm_match['gtm_account_id'] and cfg.gtm_account_id != gtm_match['gtm_account_id']:
                    cfg.gtm_account_id = gtm_match['gtm_account_id']
                    changed.append('gtm_account_id')
                if gtm_match['gtm_container_id'] and cfg.gtm_container_id != gtm_match['gtm_container_id']:
                    cfg.gtm_container_id = gtm_match['gtm_container_id']
                    changed.append('gtm_container_id')
            if gsc_match and cfg.gsc_site_url != gsc_match:
                cfg.gsc_site_url = gsc_match
                changed.append('gsc_site_url')

            if changed:
                cfg.save(update_fields=changed)
                updated_count += 1

        matched_websites.append({
            'website_id': site.id,
            'domain': site.domain,
            'ga4': ga4_match,
            'gtm': gtm_match,
            'gsc_site_url': gsc_match,
            'updated_fields': changed,
        })

    return {
        'connected': True,
        'applied': apply_changes,
        'updated_websites_count': updated_count,
        'ga4_discovered': len(ga4_by_host),
        'gtm_discovered': len(gtm_by_host),
        'gsc_discovered': len(gsc_by_host),
        'errors': errors,
        'matched_websites': matched_websites,
    }
