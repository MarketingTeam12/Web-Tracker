"""
First-Party Event Collection Endpoint (tracker/collect_views.py)
----------------------------------------------------------------
Receives tracking events (page_view, heartbeat, button_click, form_submit, visitor_left)
sent by /tracker.js, validates the website's public_tracking_id and Origin domain,
saves VisitorSession / LiveVisitorState / VisitorEvent / Lead rows into PostgreSQL,
and broadcasts real-time updates to the React dashboard over Django Channels WebSockets.
"""

import json
import logging
import time
from datetime import timedelta
from urllib.parse import urlparse
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .analytics_sync import sync_daily_metrics
from .email_service import send_lead_email_async
from .models import (
    Lead,
    LeadEvent,
    LiveVisitorState,
    SalesNotification,
    TrackingConfiguration,
    VisitorEvent,
    VisitorSession,
)


def _origin_allowed(request, config: TrackingConfiguration) -> bool:
    origin = request.headers.get('Origin') or request.headers.get('Referer') or ''
    if not origin:
        return settings.DEBUG
    host = (urlparse(origin).hostname or '').lower()
    if settings.DEBUG and host in ('localhost', '127.0.0.1'):
        return True
    allowed = [config.website.domain.lower()]
    if config.allowed_origins:
        allowed.extend([o.strip().lower() for o in config.allowed_origins.split(',') if o.strip()])
    return any(host == dom or host.endswith(f'.{dom}') for dom in allowed)


def _rate_limited(request, public_id: str) -> bool:
    ip = request.META.get('REMOTE_ADDR', 'unknown')
    key = f'wt_rl:{public_id}:{ip}'
    count = cache.get(key, 0)
    if count >= 120:
        return True
    cache.set(key, count + 1, timeout=60)
    return False


def _broadcast_ws(group: str, event_type: str, payload: dict):
    channel_layer = get_channel_layer()
    if not channel_layer:
        return
    async_to_sync(channel_layer.group_send)(
        group,
        {'type': event_type, 'payload': payload},
    )


def _build_notification_text(
    website_name: str,
    domain: str,
    event_type: str,
    page_url: str,
    label: str,
    email: str = '',
    name: str = '',
    source: str = '',
):
    if event_type == 'visitor_opened':
        src_note = f' (Source: {source})' if source else ''
        return f'New visitor opened {domain}', f'New visitor opened {domain} on {page_url}{src_note}'
    if event_type == 'page_view':
        return f'Page visit on {domain}', f'Visitor viewed {page_url} on {domain}'
    if event_type in ('phone_click', 'whatsapp_click', 'email_click'):
        pretty = event_type.replace('_', ' ').title()
        return f'{pretty} on {domain}', f'Visitor clicked {pretty} on {domain} ({page_url})'
    if event_type == 'button_click':
        return f'Button click on {domain}', f'Visitor clicked {label or "CTA"} on {domain}'
    if event_type in ('form_submit', 'confirmed_lead'):
        parts = [f'New confirmed lead from {domain} ({page_url})']
        if email:
            parts.append(f'Email: {email}')
        if name:
            parts.append(f'Name: {name}')
        if source:
            parts.append(f'Source: {source}')
        return f'New Lead ({email or domain})', ' • '.join(parts)
    if event_type == 'chat_message':
        return f'New chat message from {domain}', f'New customer message received from {domain}'
    return f'Activity on {domain}', f'{event_type} on {domain} ({page_url})'


@api_view(['GET'])
@permission_classes([AllowAny])
def widget_config_view(request):
    public_id = request.query_params.get('website_id', '').strip()
    if not public_id:
        return Response({'error': 'website_id is required'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        config = TrackingConfiguration.objects.select_related('website').get(public_tracking_id=public_id)
    except (TrackingConfiguration.DoesNotExist, ValueError):
        return Response({'error': 'Invalid website_id'}, status=status.HTTP_404_NOT_FOUND)

    return Response({
        'website_id': str(config.public_tracking_id),
        'website_name': config.website.name,
        'domain': config.website.domain,
        'tracking_enabled': config.tracking_enabled,
        'visitor_tracking_enabled': config.visitor_tracking_enabled,
        'lead_tracking_enabled': config.lead_tracking_enabled,
        'chat_enabled': config.chat_enabled,
        'welcome_message': f'Hi! Welcome to {config.website.name}. How can our team help you today?',
        'position': 'bottom-right',
    })


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def collect_event_view(request):
    data = request.data
    if not data and request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            return Response({'error': 'Invalid JSON'}, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(data, (bytes, str)):
        try:
            data = json.loads(data)
        except Exception:
            return Response({'error': 'Invalid JSON'}, status=status.HTTP_400_BAD_REQUEST)

    public_id = str(data.get('website_id', '')).strip()
    event_id = str(data.get('event_id', '')).strip()
    session_id = str(data.get('session_id', '')).strip()
    event_type = str(data.get('event_type', '')).strip()

    if not all([public_id, event_id, session_id, event_type]):
        return Response({'error': 'Missing required tracking fields'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        config = TrackingConfiguration.objects.select_related('website').get(public_tracking_id=public_id)
    except (TrackingConfiguration.DoesNotExist, ValueError):
        return Response({'error': 'Unknown website_id'}, status=status.HTTP_404_NOT_FOUND)

    if not config.tracking_enabled:
        return Response({'ignored': True, 'reason': 'Tracking disabled'}, status=status.HTTP_200_OK)

    if not _origin_allowed(request, config):
        logging.getLogger('tracker.collect').warning(
            'collect 403 origin=%r referer=%r expected_domain=%r website_id=%s',
            request.headers.get('Origin', ''),
            request.headers.get('Referer', ''),
            config.website.domain,
            public_id,
        )
        return Response({'error': 'Origin not allowed'}, status=status.HTTP_403_FORBIDDEN)

    if _rate_limited(request, public_id):
        return Response({'error': 'Rate limit exceeded'}, status=status.HTTP_429_TOO_MANY_REQUESTS)

    # Deduplicate by event_id
    if VisitorEvent.objects.filter(event_id=event_id).exists():
        return Response({'status': 'duplicate_ignored'}, status=status.HTTP_200_OK)

    website = config.website
    now = timezone.now()
    config.last_received_event_at = now
    config.save(update_fields=['last_received_event_at'])

    page_url = str(data.get('page_url', '/'))[:500]
    page_title = str(data.get('page_title', ''))[:255]
    landing_page = str(data.get('landing_page', page_url))[:500]
    referrer = str(data.get('referrer', ''))[:500]
    source = str(data.get('source', 'direct'))[:100]
    medium = str(data.get('medium', '(none)'))[:100]
    norm_site = website.domain.strip().lower().removeprefix('www.')
    norm_src = source.strip().lower().split(':')[0].removeprefix('www.')
    if norm_src and norm_src == norm_site:
        source = 'direct'
        if medium == 'referral':
            medium = '(none)'
    visitor_token = str(data.get('visitor_token', session_id))[:64]

    session, session_created = VisitorSession.objects.get_or_create(
        session_id=session_id,
        defaults={
            'website': website,
            'visitor_token': visitor_token,
            'landing_page': landing_page,
            'referrer': referrer,
            'source': source,
            'medium': medium,
            'device_type': str(data.get('device_type', 'Desktop'))[:40],
            'browser': str(data.get('browser', 'Unknown'))[:60],
            'os': str(data.get('os', 'Unknown'))[:60],
        },
    )
    session.last_seen = now
    session.save(update_fields=['last_seen'])

    live_status = 'Active'
    if event_type == 'visitor_idle':
        live_status = 'Idle'
    elif event_type == 'visitor_left':
        live_status = 'Offline'

    live_state, _ = LiveVisitorState.objects.update_or_create(
        session=session,
        defaults={
            'website': website,
            'current_page': page_url,
            'status': live_status,
            'last_heartbeat': now,
        },
    )

    # Broadcast live visitor update
    _broadcast_ws(
        'live_visitors',
        'visitor_update',
        {
            'type': 'visitor.update',
            'session_id': session.session_id,
            'website_id': website.id,
            'website_name': website.name,
            'domain': website.domain,
            'current_page': live_state.current_page,
            'landing_page': session.landing_page,
            'device_type': session.device_type,
            'browser': session.browser,
            'os': session.os,
            'source': session.source,
            'medium': session.medium,
            'status': live_state.status,
            'last_heartbeat': now.isoformat(),
        },
    )

    if event_type == 'heartbeat':
        return Response({'status': 'heartbeat_ok'}, status=status.HTTP_200_OK)

    element_label = str(data.get('element_label', ''))[:200]
    safe_meta = data.get('metadata') if isinstance(data.get('metadata'), dict) else {}

    ev = VisitorEvent.objects.create(
        website=website,
        session=session,
        event_id=event_id,
        event_type=event_type,
        page_url=page_url,
        page_title=page_title,
        element_label=element_label,
        metadata=safe_meta,
    )

    if event_type != 'heatmap_click':
        friendly_labels = {
            'visitor_opened': 'New visitor arrived',
            'page_view': 'Page viewed',
            'button_click': f'Clicked "{element_label}"' if element_label else 'Button clicked',
            'phone_click': 'Phone link clicked',
            'whatsapp_click': 'WhatsApp link clicked',
            'email_click': 'Email link clicked',
            'form_submit': 'Lead form submitted',
            'confirmed_lead': 'Lead form submitted',
            'visitor_idle': 'Visitor became idle',
            'visitor_left': 'Visitor left page',
            'scroll_depth': f'Scrolled {element_label}' if element_label else 'Scrolled page',
        }
        clean_path = page_url.split('?', 1)[0] or '/'
        friendly_msg = friendly_labels.get(event_type, event_type.replace('_', ' ').title())
        _broadcast_ws(
            'live_visitors',
            'visitor_update',
            {
                'type': 'tracking.activity',
                'activity': {
                    'id': f'pg-{ev.id}',
                    'domain': website.domain,
                    'event_type': event_type,
                    'message': f'{friendly_msg} ({clean_path})' if clean_path != '/' else friendly_msg,
                    'page_url': clean_path,
                    'timestamp': ev.created_at.isoformat(),
                },
            },
        )

    # Lead handling: ONLY confirmed form submissions create Lead records & send emails
    confirmed_lead_created = False
    if event_type in ('form_submit', 'confirmed_lead') and config.lead_tracking_enabled:
        form_type = str(data.get('form_type', 'Contact Form'))[:80]
        lead_name = str(data.get('name', ''))[:150].strip()
        lead_email = str(data.get('email', ''))[:254].strip()
        lead_phone = str(data.get('phone', ''))[:50].strip()
        dedup_cutoff = now - timedelta(seconds=60)
        existing_lead = Lead.objects.filter(
            website=website,
            created_at__gte=dedup_cutoff,
            name__iexact=lead_name,
            email__iexact=lead_email,
            phone=lead_phone,
        ).first()
        if existing_lead is not None:
            lead, created = existing_lead, False
        else:
            lead, created = Lead.objects.get_or_create(
                event_id=event_id,
                defaults={
                    'website': website,
                    'session': session,
                    'name': lead_name,
                    'email': lead_email,
                    'phone': lead_phone,
                    'form_type': form_type,
                    'landing_page': landing_page,
                    'source': source,
                    'medium': medium,
                },
            )
        if created:
            confirmed_lead_created = True
            LeadEvent.objects.create(
                website=website,
                event_type=form_type if form_type in LeadEvent.CONFIRMED_TYPES else 'Confirmed Lead',
                landing_page=landing_page,
                source=source,
                medium=medium,
            )
            if config.email_notifications_enabled:
                send_lead_email_async(lead.id)

    elif event_type in ('phone_click', 'whatsapp_click', 'email_click'):
        mapping = {
            'phone_click': 'Phone Click',
            'whatsapp_click': 'WhatsApp Click',
            'email_click': 'Email Click',
        }
        LeadEvent.objects.create(
            website=website,
            event_type=mapping[event_type],
            landing_page=landing_page,
            source=source,
            medium=medium,
        )

    is_first_pageview = (
        event_type == 'page_view'
        and not session.events.filter(event_type='page_view').exclude(event_id=event_id).exists()
    )
    sync_daily_metrics(
        website=website,
        event_type=event_type,
        session_created=is_first_pageview,
        is_confirmed_lead=confirmed_lead_created,
    )

    # Notification rules check
    rules = config.notification_rules or {}
    rule_map = {
        'visitor_opened': rules.get('new_visitor', True),
        'page_view': rules.get('page_view', False),
        'button_click': rules.get('button_click', True),
        'phone_click': rules.get('lead_intent_click', True),
        'whatsapp_click': rules.get('lead_intent_click', True),
        'email_click': rules.get('lead_intent_click', True),
        'form_submit': rules.get('confirmed_lead', True),
        'confirmed_lead': rules.get('confirmed_lead', True),
        'chat_message': rules.get('chat_message', True),
    }

    if rule_map.get(event_type, False):
        title, message = _build_notification_text(
            website.name,
            website.domain,
            event_type,
            page_url,
            element_label,
            email=str(data.get('email', '')).strip(),
            name=str(data.get('name', '')).strip(),
            source=f'{source} / {medium}',
        )
        notif = SalesNotification.objects.create(
            website=website,
            event_type=event_type,
            title=title,
            message=message,
            page_url=page_url,
            session_id=session.session_id,
            visitor_source=f'{source} / {medium}',
            metadata={'element_label': element_label, 'ts': int(time.time())},
        )
        _broadcast_ws(
            'sales_team_notifications',
            'sales_notification',
            {
                'type': 'sales.notification',
                'id': notif.id,
                'website_id': website.id,
                'website_name': website.name,
                'domain': website.domain,
                'event_type': notif.event_type,
                'title': notif.title,
                'message': notif.message,
                'page_url': notif.page_url,
                'session_id': notif.session_id,
                'visitor_source': notif.visitor_source,
                'created_at': notif.created_at.isoformat(),
            },
        )

    return Response({'status': 'recorded', 'event_id': event_id}, status=status.HTTP_201_CREATED)
