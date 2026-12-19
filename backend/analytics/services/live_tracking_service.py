import json
import os
import threading
import time
from collections import deque
from typing import Any
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.utils import timezone

LIVE_TTL_SECONDS = 60
_LOCK = threading.Lock()
_REDIS_CLIENT = None
_REDIS_CHECKED = False

# In-memory fallback stores when Redis is unavailable locally
_MEM_LIVE: dict[str, tuple[float, dict[str, Any]]] = {}
_MEM_SEEN_EVENTS: dict[str, float] = {}
_MEM_KNOWN_VISITORS: dict[str, set[str]] = {}
_MEM_PAGE_STATS: dict[str, dict[str, dict[str, Any]]] = {}
_MEM_BUTTON_STATS: dict[str, dict[str, dict[str, Any]]] = {}
_MEM_FORM_STATS: dict[str, list[dict[str, Any]]] = {}
_MEM_ACTIVITY: deque = deque(maxlen=300)


def _get_redis():
    global _REDIS_CLIENT, _REDIS_CHECKED
    if _REDIS_CHECKED:
        return _REDIS_CLIENT
    _REDIS_CHECKED = True
    url = os.getenv('REDIS_URL', '').strip()
    if not url:
        return None
    try:
        import redis
        client = redis.Redis.from_url(url, decode_responses=True, socket_connect_timeout=1.5)
        client.ping()
        _REDIS_CLIENT = client
    except Exception:
        _REDIS_CLIENT = None
    return _REDIS_CLIENT


def get_storage_backend_name() -> str:
    return 'redis' if _get_redis() is not None else 'inmemory-fallback'


def _is_duplicate_event(event_id: str) -> bool:
    if not event_id:
        return False
    r = _get_redis()
    if r:
        key = f'wt:evt:{event_id}'
        if r.get(key):
            return True
        r.set(key, '1', ex=3600)
        return False
    now = time.time()
    with _LOCK:
        # prune expired
        expired = [k for k, exp in _MEM_SEEN_EVENTS.items() if exp < now]
        for k in expired:
            _MEM_SEEN_EVENTS.pop(k, None)
        if event_id in _MEM_SEEN_EVENTS:
            return True
        _MEM_SEEN_EVENTS[event_id] = now + 3600
        return False


def _broadcast(group: str, msg_type: str, payload: dict[str, Any]):
    try:
        layer = get_channel_layer()
        if layer:
            async_to_sync(layer.group_send)(group, {'type': msg_type, 'payload': payload})
    except Exception:
        pass


def _push_activity(site: dict[str, Any], event_type: str, message: str, page_url: str, visitor_id: str, session_id: str):
    item = {
        'id': f'{int(time.time() * 1000)}-{session_id[:6]}',
        'website_slug': site.get('slug', site.get('domain', '')),
        'website_name': site.get('website_name', ''),
        'domain': site.get('domain', ''),
        'event_type': event_type,
        'message': message,
        'page_url': page_url,
        'visitor_id': visitor_id,
        'session_id': session_id,
        'timestamp': timezone.now().isoformat(),
    }
    r = _get_redis()
    if r:
        r.lpush('wt:activity', json.dumps(item))
        r.ltrim('wt:activity', 0, 299)
    else:
        with _LOCK:
            _MEM_ACTIVITY.appendleft(item)

    _broadcast('live_visitors', 'visitor_update', {'type': 'tracking.activity', 'activity': item})


def _upsert_live_session(site: dict[str, Any], data: dict[str, Any], status_val: str = 'Online'):
    slug = site.get('slug', site.get('domain', ''))
    session_id = str(data.get('session_id', '')).strip()
    if not session_id:
        return None
    now_iso = timezone.now().isoformat()
    key = f'wt:live:{slug}:{session_id}'

    existing = None
    r = _get_redis()
    if r:
        raw = r.get(key)
        if raw:
            existing = json.loads(raw)
    else:
        with _LOCK:
            entry = _MEM_LIVE.get(key)
            if entry and entry[0] > time.time():
                existing = entry[1]

    entry_time = (existing or {}).get('entry_time', now_iso)
    state = {
        'website_id': site.get('website_id'),
        'website_slug': slug,
        'website_name': site.get('website_name', ''),
        'domain': site.get('domain', ''),
        'visitor_id': str(data.get('visitor_id', ''))[:64],
        'session_id': session_id[:64],
        'current_page': str(data.get('page_url', (existing or {}).get('current_page', '/')))[:500],
        'page_title': str(data.get('page_title', (existing or {}).get('page_title', '')))[:255],
        'landing_page': str(data.get('landing_page', (existing or {}).get('landing_page', '/')))[:500],
        'device_type': str(data.get('device_type', (existing or {}).get('device_type', 'Desktop')))[:40],
        'browser': str(data.get('browser', (existing or {}).get('browser', 'Browser')))[:60],
        'entry_time': entry_time,
        'last_activity': now_iso,
        'status': status_val,
    }

    if r:
        if status_val == 'Offline':
            r.delete(key)
        else:
            r.set(key, json.dumps(state), ex=LIVE_TTL_SECONDS)
    else:
        with _LOCK:
            if status_val == 'Offline':
                _MEM_LIVE.pop(key, None)
            else:
                _MEM_LIVE[key] = (time.time() + LIVE_TTL_SECONDS, state)

    _broadcast('live_visitors', 'visitor_update', {'type': 'tracking.live_visitor', 'visitor': state})
    return state


def _resolve_pg_website(site: dict[str, Any]):
    from tracker.models import Website
    domain = str(site.get('domain', '')).strip()
    if domain:
        ws = Website.objects.filter(domain__iexact=domain).first()
        if ws:
            return ws
    wid = site.get('website_id')
    if wid is not None:
        try:
            return Website.objects.filter(pk=int(wid)).first()
        except (TypeError, ValueError):
            pass
    return None


def _persist_pg_event(site: dict[str, Any], event_type: str, data: dict[str, Any], live_status: str = 'Active'):
    try:
        from tracker.analytics_sync import sync_daily_metrics
        from tracker.models import LiveVisitorState, TrackingConfiguration, VisitorEvent, VisitorSession

        website = _resolve_pg_website(site)
        if not website:
            return

        session_id = str(data.get('session_id', '')).strip()[:64]
        if not session_id:
            return
        now = timezone.now()
        page_url = str(data.get('page_url', '/'))[:500]
        page_title = str(data.get('page_title', ''))[:255]
        landing_page = str(data.get('landing_page', page_url))[:500]
        visitor_token = str(data.get('visitor_id') or data.get('visitor_token') or session_id)[:64]

        session, session_created = VisitorSession.objects.get_or_create(
            session_id=session_id,
            defaults={
                'website': website,
                'visitor_token': visitor_token,
                'landing_page': landing_page,
                'referrer': str(data.get('referrer', ''))[:500],
                'source': str(data.get('source', 'direct'))[:100],
                'medium': str(data.get('medium', '(none)'))[:100],
                'device_type': str(data.get('device_type', 'Desktop'))[:40],
                'browser': str(data.get('browser', 'Unknown'))[:60],
                'os': str(data.get('os', 'Unknown'))[:60],
            },
        )
        session.last_seen = now
        session.save(update_fields=['last_seen'])

        LiveVisitorState.objects.update_or_create(
            session=session,
            defaults={
                'website': website,
                'current_page': page_url,
                'status': live_status,
                'last_heartbeat': now,
            },
        )

        TrackingConfiguration.objects.filter(website=website).update(last_received_event_at=now)

        if event_type in ('heartbeat', 'visitor_left'):
            return

        event_id = str(data.get('event_id', '')).strip()[:80]
        if not event_id:
            event_id = f'{event_type}-{session_id}-{int(time.time() * 1000)}'

        if VisitorEvent.objects.filter(event_id=event_id).exists():
            return

        element_label = str(data.get('button_name') or data.get('form_name') or data.get('element_label') or '')[:200]
        VisitorEvent.objects.create(
            website=website,
            session=session,
            event_id=event_id,
            event_type=event_type,
            page_url=page_url,
            page_title=page_title,
            element_label=element_label,
            metadata={'button_id': data.get('button_id', ''), 'form_id': data.get('form_id', '')},
        )
        is_first_pageview = (
            event_type == 'page_view'
            and not session.events.filter(event_type='page_view').exclude(event_id=event_id).exists()
        )
        sync_daily_metrics(
            website=website,
            event_type=event_type,
            session_created=is_first_pageview,
            is_confirmed_lead=(event_type == 'form_submit'),
        )
    except Exception:
        pass


def record_pageview(site: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    event_id = str(data.get('event_id', '')).strip()
    if _is_duplicate_event(event_id):
        return {'status': 'duplicate_ignored'}

    slug = site.get('slug', site.get('domain', ''))
    visitor_id = str(data.get('visitor_id', ''))[:64]
    session_id = str(data.get('session_id', ''))[:64]
    page_url = str(data.get('page_url', '/'))[:500]
    is_new_session = bool(data.get('is_new_session', False))

    state = _upsert_live_session(site, data, 'Online')
    _persist_pg_event(site, 'page_view', data, 'Active')

    with _LOCK:
        known = _MEM_KNOWN_VISITORS.setdefault(slug, set())
        is_returning = visitor_id in known and is_new_session
        known.add(visitor_id)

        site_pages = _MEM_PAGE_STATS.setdefault(slug, {})
        pg = site_pages.setdefault(page_url, {
            'page_url': page_url,
            'page_views': 0,
            'visitors': set(),
            'sessions': set(),
            'new_visitors': 0,
            'returning_visitors': 0,
        })
        pg['page_views'] += 1
        if visitor_id:
            pg['visitors'].add(visitor_id)
        if session_id:
            pg['sessions'].add(session_id)
        if is_new_session:
            if is_returning:
                pg['returning_visitors'] += 1
            else:
                pg['new_visitors'] += 1

    if is_new_session:
        _push_activity(site, 'visitor_opened', f'New visitor opened {site["domain"]}', page_url, visitor_id, session_id)
    _push_activity(site, 'page_view', f'Visitor opened {page_url} on {site["domain"]}', page_url, visitor_id, session_id)

    return {'status': 'recorded', 'storage': get_storage_backend_name(), 'live_state': state}


def record_heartbeat(site: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    status_val = 'Inactive' if data.get('visibility') == 'hidden' else 'Online'
    state = _upsert_live_session(site, data, status_val)
    _persist_pg_event(site, 'heartbeat', data, 'Idle' if status_val == 'Inactive' else 'Active')
    return {'status': 'heartbeat_ok', 'storage': get_storage_backend_name(), 'live_state': state}


def record_button_click(site: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    event_id = str(data.get('event_id', '')).strip()
    if _is_duplicate_event(event_id):
        return {'status': 'duplicate_ignored'}

    slug = site.get('slug', site.get('domain', ''))
    button_id = str(data.get('button_id', 'button'))[:120]
    button_name = str(data.get('button_name', button_id))[:120]
    page_url = str(data.get('page_url', '/'))[:500]
    visitor_id = str(data.get('visitor_id', ''))[:64]
    session_id = str(data.get('session_id', ''))[:64]

    _upsert_live_session(site, data, 'Online')
    _persist_pg_event(site, 'button_click', data, 'Active')

    key = f'{button_name}::{page_url}'
    with _LOCK:
        site_btns = _MEM_BUTTON_STATS.setdefault(slug, {})
        btn = site_btns.setdefault(key, {
            'button_id': button_id,
            'button_name': button_name,
            'page_url': page_url,
            'total_clicks': 0,
            'unique_visitors': set(),
        })
        btn['total_clicks'] += 1
        if visitor_id:
            btn['unique_visitors'].add(visitor_id)

    _push_activity(
        site,
        'button_click',
        f'Visitor clicked {button_name} on {site["domain"]}',
        page_url,
        visitor_id,
        session_id,
    )
    return {'status': 'recorded', 'button_name': button_name}


def record_form_submit(site: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    event_id = str(data.get('event_id', '')).strip()
    if _is_duplicate_event(event_id):
        return {'status': 'duplicate_ignored'}

    slug = site.get('slug', site.get('domain', ''))
    form_id = str(data.get('form_id', 'form'))[:120]
    form_name = str(data.get('form_name', form_id))[:120]
    page_url = str(data.get('page_url', '/'))[:500]
    visitor_id = str(data.get('visitor_id', ''))[:64]
    session_id = str(data.get('session_id', ''))[:64]
    submission_status = str(data.get('submission_status', 'success'))[:40]

    if submission_status != 'success':
        return {'status': 'ignored_non_success'}

    _upsert_live_session(site, data, 'Online')
    _persist_pg_event(site, 'form_submit', data, 'Active')

    with _LOCK:
        forms = _MEM_FORM_STATS.setdefault(slug, [])
        forms.insert(0, {
            'event_id': event_id,
            'website_slug': slug,
            'domain': site.get('domain', ''),
            'form_id': form_id,
            'form_name': form_name,
            'page_url': page_url,
            'visitor_id': visitor_id,
            'session_id': session_id,
            'submission_status': submission_status,
            'timestamp': timezone.now().isoformat(),
        })
        del forms[200:]

    _push_activity(
        site,
        'form_submit',
        f'Visitor submitted {form_name} on {site["domain"]}',
        page_url,
        visitor_id,
        session_id,
    )
    return {'status': 'recorded', 'form_name': form_name}


def record_session_end(site: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    state = _upsert_live_session(site, data, 'Offline')
    _persist_pg_event(site, 'visitor_left', data, 'Offline')
    page_url = str(data.get('page_url', '/'))[:500]
    visitor_id = str(data.get('visitor_id', ''))[:64]
    session_id = str(data.get('session_id', ''))[:64]
    _push_activity(site, 'visitor_left', f'Visitor left {site["domain"]}', page_url, visitor_id, session_id)
    return {'status': 'session_ended', 'live_state': state}


def get_live_visitors(website_filter: str = '') -> list[dict[str, Any]]:
    now = time.time()
    results = []
    r = _get_redis()
    if r:
        pattern = f'wt:live:{website_filter}:*' if website_filter else 'wt:live:*'
        for k in r.scan_iter(match=pattern, count=200):
            raw = r.get(k)
            if raw:
                results.append(json.loads(raw))
    else:
        with _LOCK:
            expired = [k for k, (exp, _) in _MEM_LIVE.items() if exp <= now]
            for k in expired:
                _MEM_LIVE.pop(k, None)
            for _, (_, state) in _MEM_LIVE.items():
                if not website_filter or state.get('website_slug') == website_filter or state.get('domain') == website_filter:
                    results.append(state)

    results.sort(key=lambda x: x.get('last_activity', ''), reverse=True)
    return results


def get_activity_feed(website_filter: str = '', event_type_filter: str = '') -> list[dict[str, Any]]:
    r = _get_redis()
    if r:
        items = [json.loads(x) for x in r.lrange('wt:activity', 0, 199)]
    else:
        with _LOCK:
            items = list(_MEM_ACTIVITY)

    if website_filter:
        items = [i for i in items if i.get('website_slug') == website_filter or i.get('domain') == website_filter]
    if event_type_filter:
        items = [i for i in items if i.get('event_type') == event_type_filter]
    return items[:100]


def get_website_buttons(slug: str) -> list[dict[str, Any]]:
    with _LOCK:
        site_btns = _MEM_BUTTON_STATS.get(slug, {})
        rows = [
            {
                'button_id': b['button_id'],
                'button_name': b['button_name'],
                'page_url': b['page_url'],
                'total_clicks': b['total_clicks'],
                'unique_visitors': len(b['unique_visitors']),
            }
            for b in site_btns.values()
        ]
    rows.sort(key=lambda x: x['total_clicks'], reverse=True)
    return rows


def get_website_pages(slug: str) -> list[dict[str, Any]]:
    with _LOCK:
        site_pages = _MEM_PAGE_STATS.get(slug, {})
        rows = [
            {
                'page_url': p['page_url'],
                'page_views': p['page_views'],
                'unique_visitors': len(p['visitors']),
                'sessions': len(p['sessions']),
                'new_visitors': p['new_visitors'],
                'returning_visitors': p['returning_visitors'],
            }
            for p in site_pages.values()
        ]
    if not rows:
        try:
            from django.db.models import Count
            from tracker.models import VisitorEvent, Website
            domain = slug.replace('-', '.') if '.' not in slug else slug
            ws = Website.objects.filter(domain__iexact=domain).first() or Website.objects.filter(domain__iexact=slug).first()
            if ws:
                pg_rows = (
                    VisitorEvent.objects.filter(website=ws, event_type='page_view')
                    .values('page_url')
                    .annotate(
                        page_views=Count('id'),
                        unique_visitors=Count('session__visitor_token', distinct=True),
                        sessions=Count('session_id', distinct=True),
                    )
                    .order_by('-page_views')[:50]
                )
                rows = [
                    {
                        'page_url': r['page_url'],
                        'page_views': r['page_views'],
                        'unique_visitors': r['unique_visitors'],
                        'sessions': r['sessions'],
                        'new_visitors': r['unique_visitors'],
                        'returning_visitors': 0,
                    }
                    for r in pg_rows
                ]
        except Exception:
            pass
    rows.sort(key=lambda x: x['page_views'], reverse=True)
    return rows


def get_website_forms(slug: str) -> list[dict[str, Any]]:
    with _LOCK:
        return list(_MEM_FORM_STATS.get(slug, []))


def get_tracking_overview(all_sites: list[dict[str, Any]]) -> dict[str, Any]:
    live = get_live_visitors()
    total_page_views = 0
    total_button_clicks = 0
    total_form_submissions = 0
    unique_visitors = set()

    with _LOCK:
        for slug, pages in _MEM_PAGE_STATS.items():
            for p in pages.values():
                total_page_views += p['page_views']
                unique_visitors.update(p['visitors'])
        for slug, btns in _MEM_BUTTON_STATS.items():
            for b in btns.values():
                total_button_clicks += b['total_clicks']
        for slug, forms in _MEM_FORM_STATS.items():
            total_form_submissions += len(forms)

    return {
        'total_websites': len(all_sites),
        'online_visitors': len(live),
        'total_visitors': len(unique_visitors),
        'total_page_views': total_page_views,
        'total_button_clicks': total_button_clicks,
        'total_form_submissions': total_form_submissions,
        'storage_backend': get_storage_backend_name(),
    }
