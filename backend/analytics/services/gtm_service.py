from typing import Any
import time
from django.core.cache import cache
from django.utils import timezone
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from tracker.models import TrackingConfiguration
from ..utils.authentication import get_google_credentials
from ..utils.error_handler import build_service_status
from .snapshot_service import get_snapshot, run_with_retry, save_snapshot

GTM_DISCOVERY_CACHE_KEY = 'analytics:gtm:discovered_containers'


def _load_mapped_gtm_containers() -> list[dict[str, Any]]:
    """Load existing mapped GTM containers directly from PostgreSQL without Google API calls."""
    qs = (
        TrackingConfiguration.objects.exclude(gtm_container_id='')
        .select_related('website')
        .order_by('website__domain')
    )
    by_container: dict[str, dict[str, Any]] = {}
    for cfg in qs:
        cid = (cfg.gtm_container_id or '').strip()
        if not cid or cid in by_container:
            continue
        by_container[cid] = {
            'account_id': (cfg.gtm_account_id or '').strip(),
            'account_name': cfg.website.name or cfg.website.domain,
            'container_id': cid,
            'internal_container_id': '',
            'container_name': cfg.website.domain,
            'usage_context': 'web',
            'source': 'mapped',
        }
    return list(by_container.values())


def _merge_containers(
    mapped: list[dict[str, Any]],
    discovered: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge mapped PostgreSQL containers with discovered Google containers without overwriting mappings."""
    merged: dict[str, dict[str, Any]] = {c['container_id']: dict(c) for c in mapped if c.get('container_id')}
    for item in discovered:
        cid = item.get('container_id', '')
        if not cid:
            continue
        if cid in merged:
            # Enrich missing account_name/usage_context without overwriting mapped container_id
            if item.get('account_name') and not merged[cid].get('account_name'):
                merged[cid]['account_name'] = item['account_name']
            if item.get('container_name'):
                merged[cid]['container_name'] = item['container_name']
            if item.get('internal_container_id'):
                merged[cid]['internal_container_id'] = item['internal_container_id']
        else:
            merged[cid] = {**item, 'source': 'discovered'}
    return list(merged.values())


def discover_gtm_containers(
    discover: bool = False,
    force_refresh: bool = False,
    max_accounts: int = 12,
) -> dict[str, Any]:
    """
    Return mapped GTM containers from PostgreSQL immediately (< 2s).
    Only queries Google Tag Manager API when discover=True, using bounded pagination,
    caching, and safe 429/error handling without indefinite retries.
    """
    mapped = _load_mapped_gtm_containers()
    cached = cache.get(GTM_DISCOVERY_CACHE_KEY)

    if not discover:
        if cached and isinstance(cached.get('containers'), list):
            merged = _merge_containers(mapped, cached['containers'])
            return {
                'connected': True,
                'source': 'cache+database',
                'cached': True,
                'partial': bool(cached.get('partial', False)),
                'error': cached.get('error', ''),
                'warnings': cached.get('warnings', []),
                'count': len(merged),
                'containers': merged,
            }
        return {
            'connected': True,
            'source': 'database',
            'cached': False,
            'partial': False,
            'error': '',
            'warnings': [],
            'count': len(mapped),
            'containers': mapped,
        }

    if not force_refresh and cached:
        merged = _merge_containers(mapped, cached.get('containers', []))
        return {
            **cached,
            'cached': True,
            'count': len(merged),
            'containers': merged,
        }

    creds, auth_err = get_google_credentials()
    if auth_err or not creds:
        return {
            'connected': bool(mapped),
            'source': 'database',
            'cached': False,
            'partial': True,
            'error': auth_err or 'Google credentials unavailable.',
            'warnings': [],
            'count': len(mapped),
            'containers': mapped,
        }

    discovered: list[dict[str, Any]] = []
    warnings: list[str] = []
    partial = False
    rate_limited = False

    try:
        service = build('tagmanager', 'v2', credentials=creds, cache_discovery=False)

        # Controlled pagination for accounts().list()
        accounts: list[dict[str, Any]] = []
        page_token = None
        while True:
            acc_resp = service.accounts().list(pageToken=page_token).execute(num_retries=0)
            accounts.extend(acc_resp.get('account', []))
            page_token = acc_resp.get('nextPageToken')
            if not page_token or len(accounts) >= max_accounts:
                break

        if len(accounts) > max_accounts:
            partial = True
            warnings.append(f'Scanned first {max_accounts} of {len(accounts)} GTM accounts to avoid API rate limits.')
            accounts = accounts[:max_accounts]

        for idx, acc in enumerate(accounts):
            acc_id = acc.get('accountId', '')
            acc_name = acc.get('name', '')
            if idx > 0:
                time.sleep(0.15)
            try:
                c_token = None
                while True:
                    cont_resp = service.accounts().containers().list(
                        parent=acc['path'],
                        pageToken=c_token,
                    ).execute(num_retries=0)
                    for cont in cont_resp.get('container', []):
                        discovered.append({
                            'account_id': acc_id,
                            'account_name': acc_name,
                            'container_id': cont.get('publicId', ''),
                            'internal_container_id': cont.get('containerId', ''),
                            'container_name': cont.get('name', ''),
                            'usage_context': ', '.join(cont.get('usageContext', [])),
                        })
                    c_token = cont_resp.get('nextPageToken')
                    if not c_token:
                        break
            except HttpError as exc:
                status_code = getattr(exc.resp, 'status', None)
                partial = True
                if status_code == 429:
                    rate_limited = True
                    warnings.append('Google Tag Manager API rate limit (429) reached. Returning partial results.')
                    break
                warnings.append(f'Account {acc_id} failed (HTTP {status_code}).')
            except Exception as exc:
                partial = True
                warnings.append(f'Account {acc_id} failed: {exc}')

        merged = _merge_containers(mapped, discovered)
        err_msg = 'Google Tag Manager API rate limit (429) reached; showing partial & mapped containers.' if rate_limited else ''
        result = {
            'connected': True,
            'source': 'google+database',
            'cached': False,
            'partial': partial,
            'error': err_msg,
            'warnings': warnings,
            'count': len(merged),
            'containers': merged,
        }
        cache.set(GTM_DISCOVERY_CACHE_KEY, result, timeout=600)
        return result
    except HttpError as exc:
        status_code = getattr(exc.resp, 'status', None)
        return {
            'connected': bool(mapped),
            'source': 'database',
            'cached': False,
            'partial': True,
            'error': f'GTM API HTTP {status_code} error; showing mapped containers.',
            'warnings': warnings,
            'count': len(mapped),
            'containers': mapped,
        }
    except Exception as exc:
        return {
            'connected': bool(mapped),
            'source': 'database',
            'cached': False,
            'partial': True,
            'error': f'GTM discovery error: {exc}',
            'warnings': warnings,
            'count': len(mapped),
            'containers': mapped,
        }


def fetch_gtm_details(website: dict[str, Any], force_refresh: bool = False) -> dict[str, Any]:
    account_id = str(website.get('gtm_account_id', '')).strip()
    container_id = str(website.get('gtm_container_id', '')).strip()

    if not container_id:
        return build_service_status(
            configured=False,
            connected=False,
            error='GTM Container ID is not configured in analytics_websites.json.',
        )

    creds, auth_err = get_google_credentials()
    gtm_url = (
        f'https://tagmanager.google.com/#/container/accounts/{account_id}/containers'
        if account_id
        else 'https://tagmanager.google.com/'
    )
    gtm_script = (
        f'<script async src="https://www.googletagmanager.com/gtm.js?id={container_id}"></script>\n'
        '<script>\n'
        '  window.dataLayer = window.dataLayer || [];\n'
        '  function gtag(){dataLayer.push(arguments);}\n'
        "  gtag('js', new Date());\n"
        '</script>'
    )
    if auth_err or not creds:
        return build_service_status(
            configured=True,
            connected=False,
            error=auth_err or 'Google credentials unavailable.',
            data={
                'container_id': container_id,
                'account_id': account_id,
                'gtm_url': gtm_url,
                'gtm_script': gtm_script,
            },
        )

    cache_key = f'analytics:gtm:{website["website_id"]}:{container_id}'
    if not force_refresh:
        cached = cache.get(cache_key)
        if cached:
            return cached
        snap = get_snapshot(website['website_id'], 'gtm', 'default')
        if snap:
            cache.set(cache_key, snap, timeout=600)
            return snap

    try:
        service = build('tagmanager', 'v2', credentials=creds, cache_discovery=False)
        accounts_resp = run_with_retry(lambda: service.accounts().list().execute())
        accounts = accounts_resp.get('account', [])

        matched_account = None
        matched_container = None

        for acc in accounts:
            if account_id and acc.get('accountId') != account_id:
                continue
            containers_resp = run_with_retry(
                lambda p=acc['path']: service.accounts().containers().list(parent=p).execute()
            )
            for cont in containers_resp.get('container', []):
                if cont.get('publicId') == container_id or cont.get('containerId') == container_id:
                    matched_account = acc
                    matched_container = cont
                    break
            if matched_container:
                break

        if not matched_container:
            return build_service_status(
                configured=True,
                connected=False,
                error=f'GTM container {container_id} not found under authorized Google account.',
                data={'container_id': container_id, 'account_id': account_id},
            )

        cont_path = matched_container['path']
        workspaces_resp = run_with_retry(
            lambda: service.accounts().containers().workspaces().list(parent=cont_path).execute()
        )
        workspaces = workspaces_resp.get('workspace', [])
        ws = workspaces[0] if workspaces else None

        tags, triggers, variables = [], [], []
        if ws:
            ws_path = ws['path']
            tags = [
                {'name': t.get('name'), 'type': t.get('type'), 'paused': t.get('paused', False)}
                for t in run_with_retry(
                    lambda: service.accounts().containers().workspaces().tags().list(parent=ws_path).execute()
                ).get('tag', [])
            ]
            triggers = [
                {'name': tr.get('name'), 'type': tr.get('type')}
                for tr in run_with_retry(
                    lambda: service.accounts().containers().workspaces().triggers().list(parent=ws_path).execute()
                ).get('trigger', [])
            ]
            variables = [
                {'name': v.get('name'), 'type': v.get('type')}
                for v in run_with_retry(
                    lambda: service.accounts().containers().workspaces().variables().list(parent=ws_path).execute()
                ).get('variable', [])
            ]

        live_version = None
        try:
            lv = run_with_retry(lambda: service.accounts().containers().versions().live(parent=cont_path).execute())
            live_version = {
                'version_id': lv.get('containerVersionId'),
                'name': lv.get('name') or f'Version {lv.get("containerVersionId")}',
            }
        except Exception:
            live_version = None

        latest_version = None
        try:
            vh = run_with_retry(
                lambda: service.accounts().containers().version_headers().latest(parent=cont_path).execute()
            )
            latest_version = {
                'version_id': vh.get('containerVersionId'),
                'name': vh.get('name') or f'Version {vh.get("containerVersionId")}',
            }
        except Exception:
            latest_version = live_version

        payload = build_service_status(
            configured=True,
            connected=True,
            last_fetched=timezone.now().isoformat(),
            data={
                'account_id': matched_account.get('accountId'),
                'account_name': matched_account.get('name'),
                'container_id': matched_container.get('publicId'),
                'container_name': matched_container.get('name'),
                'container_type': ', '.join(matched_container.get('usageContext', [])),
                'workspace_name': ws.get('name') if ws else 'Default Workspace',
                'tags': tags,
                'triggers': triggers,
                'variables': variables,
                'tags_count': len(tags),
                'triggers_count': len(triggers),
                'variables_count': len(variables),
                'published_version': live_version,
                'latest_version': latest_version,
                'container_status': 'Published' if live_version else 'Draft / Unpublished',
                'gtm_url': matched_container.get('tagManagerUrl')
                or f'https://tagmanager.google.com/#/container/accounts/{matched_account.get("accountId")}/containers/{matched_container.get("containerId")}/workspaces',
            },
        )
        cache.set(cache_key, payload, timeout=600)
        save_snapshot(website['website_id'], 'gtm', payload, 'default')
        return payload
    except Exception as exc:
        err_payload = build_service_status(
            configured=True,
            connected=False,
            error=f'GTM API error: {exc}',
            data={'container_id': container_id, 'account_id': account_id},
        )
        save_snapshot(website['website_id'], 'gtm', err_payload, 'default')
        return err_payload
