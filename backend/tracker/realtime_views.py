from datetime import timedelta
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .email_service import send_lead_email_async
from .models import (
    ChatConversation,
    ChatMessage,
    EmailDeliveryLog,
    Lead,
    LiveVisitorState,
    NotificationReadStatus,
    SalesNotification,
    TrackingConfiguration,
    VisitorEvent,
    VisitorSession,
)
from .permissions import IsDeveloperOrReadOnly

User = get_user_model()


def _get_current_user(request):
    raw_user = getattr(getattr(request, '_request', request), 'user', None) or getattr(request, 'user', None)
    if raw_user and raw_user.is_authenticated:
        return raw_user
    if not settings.DEBUG:
        return None
    # Local DEBUG convenience fallback when testing without login page
    username = request.headers.get('X-Agent-Username', '').strip()
    if username:
        user, _ = User.objects.get_or_create(username=username, defaults={'is_active': True})
        return user
    user = User.objects.filter(is_active=True).order_by('id').first()
    if not user:
        user, _ = User.objects.get_or_create(username='sales_agent', defaults={'is_active': True})
    return user


def _broadcast(group: str, event_type: str, payload: dict):
    layer = get_channel_layer()
    if layer:
        async_to_sync(layer.group_send)(group, {'type': event_type, 'payload': payload})


# ── Phase 5: Live Visitor Monitoring & Timeline ──────────────────────────────

def _expire_stale_live_visitors():
    """Mark live visitors offline when last heartbeat > 60 seconds ago."""
    LiveVisitorState.objects.filter(
        status__in=['Active', 'Idle'],
        last_heartbeat__lt=timezone.now() - timedelta(seconds=60),
    ).update(status='Offline')


@api_view(['GET'])
def live_visitors_view(request):
    from analytics.services.live_tracking_service import get_live_visitors as get_redis_live

    _expire_stale_live_visitors()

    website_id = request.query_params.get('website_id')
    qs = LiveVisitorState.objects.select_related('website', 'session').filter(status__in=['Active', 'Idle'])
    if website_id:
        qs = qs.filter(website_id=website_id)

    rows = []
    seen_sessions = set()
    for lv in qs[:100]:
        s = lv.session
        seen_sessions.add(s.session_id)
        duration_sec = int((lv.last_heartbeat - s.first_seen).total_seconds())
        rows.append({
            'session_id': s.session_id,
            'website_id': lv.website_id,
            'website_name': lv.website.name,
            'domain': lv.website.domain,
            'current_page': lv.current_page,
            'landing_page': s.landing_page,
            'referrer': s.referrer,
            'country': s.country,
            'device_type': s.device_type,
            'browser': s.browser,
            'os': s.os,
            'source': s.source,
            'medium': s.medium,
            'status': lv.status,
            'first_seen': s.first_seen.isoformat(),
            'last_heartbeat': lv.last_heartbeat.isoformat(),
            'duration_seconds': max(0, duration_sec),
        })

    # Merge temporary Redis / live_tracking_service presence (60s TTL)
    for rv in get_redis_live():
        sid = rv.get('session_id', '')
        if sid and sid not in seen_sessions:
            rows.append({
                'session_id': sid,
                'website_id': rv.get('website_id', 0),
                'website_name': rv.get('website_name', ''),
                'domain': rv.get('domain', ''),
                'current_page': rv.get('current_page', '/'),
                'landing_page': rv.get('landing_page', '/'),
                'referrer': '',
                'country': '',
                'device_type': rv.get('device_type', 'Desktop'),
                'browser': rv.get('browser', 'Browser'),
                'os': '',
                'source': 'direct',
                'medium': '(none)',
                'status': 'Active' if rv.get('status') == 'Online' else rv.get('status', 'Active'),
                'first_seen': rv.get('entry_time', ''),
                'last_heartbeat': rv.get('last_activity', ''),
                'duration_seconds': 0,
            })

    return Response(rows)


@api_view(['GET'])
def visitor_sessions_list_view(request):
    """Return paginated website visitor sessions (Active, Idle, and Offline) across tracked sites."""
    _expire_stale_live_visitors()

    website_id = request.query_params.get('website_id')
    status_filter = request.query_params.get('status', '').strip()
    search = request.query_params.get('search', '').strip()
    try:
        page = max(1, int(request.query_params.get('page', 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = min(100, max(1, int(request.query_params.get('page_size', 20))))
    except (TypeError, ValueError):
        page_size = 20

    qs = VisitorSession.objects.select_related('website', 'live_state').all()
    if website_id:
        qs = qs.filter(website_id=website_id)
    if status_filter in ('Active', 'Idle', 'Offline'):
        qs = qs.filter(live_state__status=status_filter)
    if search:
        qs = qs.filter(
            Q(website__domain__icontains=search)
            | Q(landing_page__icontains=search)
            | Q(live_state__current_page__icontains=search)
            | Q(source__icontains=search)
            | Q(browser__icontains=search)
            | Q(session_id__icontains=search)
        )

    total = qs.count()
    total_pages = max(1, (total + page_size - 1) // page_size)
    if page > total_pages:
        page = total_pages
    offset = (page - 1) * page_size

    rows = []
    for s in qs[offset:offset + page_size]:
        lv = getattr(s, 'live_state', None)
        current_status = lv.status if lv else 'Offline'
        current_page = lv.current_page if lv else (s.landing_page or '/')
        last_activity = lv.last_heartbeat if lv else s.last_seen
        rows.append({
            'id': s.id,
            'session_id': s.session_id,
            'visitor_token': s.visitor_token,
            'website_id': s.website_id,
            'website_name': s.website.name,
            'domain': s.website.domain,
            'landing_page': s.landing_page or '/',
            'current_page': current_page,
            'source': s.source or 'direct',
            'medium': s.medium or '(none)',
            'device_type': s.device_type or 'Desktop',
            'browser': s.browser or 'Unknown',
            'os': s.os or 'Unknown',
            'country': s.country or '',
            'status': current_status,
            'first_seen': s.first_seen.isoformat(),
            'last_seen': last_activity.isoformat(),
        })

    return Response({
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': total_pages,
        'visitors': rows,
    })


@api_view(['GET'])
def visitor_events_view(request):
    website_id = request.query_params.get('website_id')
    qs = VisitorEvent.objects.select_related('website', 'session').all()
    if website_id:
        qs = qs.filter(website_id=website_id)
    rows = [
        {
            'id': ev.id,
            'website_id': ev.website_id,
            'website_name': ev.website.name,
            'domain': ev.website.domain,
            'session_id': ev.session.session_id,
            'event_type': ev.event_type,
            'page_url': ev.page_url,
            'page_title': ev.page_title,
            'element_label': ev.element_label,
            'created_at': ev.created_at.isoformat(),
        }
        for ev in qs[:100]
    ]
    return Response(rows)


# ── Phase 6: Persistent Sales Notifications (Per-User Read Status) ───────────

def _get_notification_user(request):
    """Resolve authenticated user or shared dashboard user for notification read-status persistence."""
    user = _get_current_user(request)
    if user:
        return user
    username = request.headers.get('X-Agent-Username', '').strip()
    if username:
        user, _ = User.objects.get_or_create(username=username, defaults={'is_active': True})
        return user
    user = User.objects.filter(is_active=True).order_by('id').first()
    if not user:
        user, _ = User.objects.get_or_create(username='sales_agent', defaults={'is_active': True})
    return user


@api_view(['GET'])
def notifications_list_view(request):
    user = _get_notification_user(request)
    qs = SalesNotification.objects.select_related('website').all()

    website_id = request.query_params.get('website_id')
    event_type = request.query_params.get('event_type')
    search = request.query_params.get('search', '').strip()
    if website_id:
        qs = qs.filter(website_id=website_id)
    if event_type:
        qs = qs.filter(event_type=event_type)
    if search:
        qs = qs.filter(Q(title__icontains=search) | Q(message__icontains=search) | Q(page_url__icontains=search))

    notifications = list(qs[:100])
    read_ids = set()
    if user:
        read_ids = set(
            NotificationReadStatus.objects.filter(
                user=user,
                notification_id__in=[n.id for n in notifications],
                is_read=True,
            ).values_list('notification_id', flat=True)
        )

    data = [
        {
            'id': n.id,
            'website_id': n.website_id,
            'website_name': n.website.name,
            'domain': n.website.domain,
            'event_type': n.event_type,
            'title': n.title,
            'message': n.message,
            'page_url': n.page_url,
            'session_id': n.session_id,
            'visitor_source': n.visitor_source,
            'is_read': n.id in read_ids,
            'created_at': n.created_at.isoformat(),
        }
        for n in notifications
    ]
    return Response(data)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def mark_notification_read_view(request, pk):
    user = _get_notification_user(request)
    if not user:
        return Response({'error': 'No user context'}, status=status.HTTP_400_BAD_REQUEST)
    notif = get_object_or_404(SalesNotification, pk=pk)
    NotificationReadStatus.objects.update_or_create(
        notification=notif,
        user=user,
        defaults={'is_read': True, 'read_at': timezone.now()},
    )
    return Response({'status': 'read', 'id': notif.id})


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def mark_all_notifications_read_view(request):
    user = _get_notification_user(request)
    if not user:
        return Response({'error': 'No user context'}, status=status.HTTP_400_BAD_REQUEST)
    now = timezone.now()
    all_ids = list(SalesNotification.objects.values_list('id', flat=True))
    existing_ids = set(
        NotificationReadStatus.objects.filter(user=user, notification_id__in=all_ids).values_list(
            'notification_id', flat=True
        )
    )
    to_create = [
        NotificationReadStatus(notification_id=nid, user=user, is_read=True, read_at=now)
        for nid in all_ids
        if nid not in existing_ids
    ]
    if to_create:
        NotificationReadStatus.objects.bulk_create(to_create, ignore_conflicts=True)
    NotificationReadStatus.objects.filter(user=user, is_read=False).update(is_read=True, read_at=now)
    return Response({'status': 'all_read', 'marked_count': len(all_ids)})


# ── Phase 7: Lead CRM & Email Delivery Logs ──────────────────────────────────

@api_view(['GET'])
def crm_leads_list_view(request):
    qs = Lead.objects.select_related('website', 'assigned_to', 'session').all()
    website_id = request.query_params.get('website_id')
    lead_status = request.query_params.get('status')
    search = request.query_params.get('search', '').strip()
    if website_id:
        qs = qs.filter(website_id=website_id)
    if lead_status:
        qs = qs.filter(status=lead_status)
    if search:
        qs = qs.filter(
            Q(name__icontains=search)
            | Q(email__icontains=search)
            | Q(phone__icontains=search)
            | Q(website__domain__icontains=search)
        )

    rows = [
        {
            'id': lead.id,
            'website_id': lead.website_id,
            'website_name': lead.website.name,
            'domain': lead.website.domain,
            'session_id': lead.session.session_id if lead.session else '',
            'name': lead.name,
            'email': lead.email,
            'phone': lead.phone,
            'form_type': lead.form_type,
            'landing_page': lead.landing_page,
            'source': lead.source,
            'medium': lead.medium,
            'status': lead.status,
            'assigned_to': lead.assigned_to_id,
            'assigned_to_name': lead.assigned_to.username if lead.assigned_to else '',
            'notes': lead.notes,
            'created_at': lead.created_at.isoformat(),
        }
        for lead in qs[:200]
    ]
    return Response(rows)


@api_view(['PATCH'])
@permission_classes([IsDeveloperOrReadOnly])
def crm_lead_update_view(request, pk):
    lead = get_object_or_404(Lead, pk=pk)
    if 'status' in request.data:
        lead.status = request.data['status']
    if 'notes' in request.data:
        lead.notes = request.data['notes']
    if 'assigned_to' in request.data:
        lead.assigned_to_id = request.data['assigned_to'] or None
    lead.save()
    return Response({'status': lead.status, 'notes': lead.notes, 'assigned_to': lead.assigned_to_id})


@api_view(['GET'])
def email_logs_list_view(request):
    logs = EmailDeliveryLog.objects.select_related('lead', 'lead__website').all()[:100]
    return Response([
        {
            'id': log.id,
            'lead_id': log.lead_id,
            'domain': log.lead.website.domain,
            'recipient': log.recipient,
            'subject': log.subject,
            'status': log.status,
            'attempts': log.attempts,
            'error_message': log.error_message,
            'sent_at': log.sent_at.isoformat() if log.sent_at else None,
            'created_at': log.created_at.isoformat(),
        }
        for log in logs
    ])


@api_view(['POST'])
@permission_classes([IsDeveloperOrReadOnly])
def retry_email_log_view(request, pk):
    log = get_object_or_404(EmailDeliveryLog, pk=pk)
    send_lead_email_async(log.lead_id)
    return Response({'status': 'retry_queued'})


# ── Phase 8 & 9: Live Customer Chat (Public Widget + Sales Team) ─────────────

@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def public_chat_start_view(request):
    public_id = str(request.data.get('website_id', '')).strip()
    session_id = str(request.data.get('session_id', '')).strip()
    visitor_token = str(request.data.get('visitor_token', session_id)).strip()
    message_text = str(request.data.get('message', '')).strip()[:2000]
    visitor_name = str(request.data.get('visitor_name', 'Visitor')).strip()[:120]

    if not public_id or not message_text:
        return Response({'error': 'website_id and message required'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        config = TrackingConfiguration.objects.select_related('website').get(public_tracking_id=public_id)
    except (TrackingConfiguration.DoesNotExist, ValueError):
        return Response({'error': 'Invalid website_id'}, status=status.HTTP_404_NOT_FOUND)

    session = VisitorSession.objects.filter(session_id=session_id).first() if session_id else None
    conv = ChatConversation.objects.create(
        website=config.website,
        session=session,
        visitor_token=visitor_token or 'anon',
        visitor_name=visitor_name or 'Visitor',
        status='New',
    )
    msg = ChatMessage.objects.create(
        conversation=conv,
        sender_type='visitor',
        message=message_text,
    )

    notif = SalesNotification.objects.create(
        website=config.website,
        event_type='chat_message',
        title=f'New customer chat from {config.website.domain}',
        message=f'{visitor_name}: {message_text[:120]}',
        page_url=session.landing_page if session else '/',
        session_id=session_id,
        visitor_source=f'{session.source} / {session.medium}' if session else 'direct',
    )
    _broadcast(
        'sales_team_notifications',
        'sales_notification',
        {
            'type': 'sales.notification',
            'id': notif.id,
            'website_id': config.website_id,
            'website_name': config.website.name,
            'domain': config.website.domain,
            'event_type': 'chat_message',
            'title': notif.title,
            'message': notif.message,
            'conversation_id': str(conv.conversation_id),
            'created_at': notif.created_at.isoformat(),
        },
    )

    return Response({
        'conversation_id': str(conv.conversation_id),
        'message_id': msg.id,
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def public_chat_message_view(request):
    conv_id = str(request.data.get('conversation_id', '')).strip()
    visitor_token = str(request.data.get('visitor_token', '')).strip()
    message_text = str(request.data.get('message', '')).strip()[:2000]

    if not conv_id or not message_text:
        return Response({'error': 'conversation_id and message required'}, status=status.HTTP_400_BAD_REQUEST)

    conv = get_object_or_404(ChatConversation, conversation_id=conv_id)
    if conv.visitor_token != visitor_token:
        return Response({'error': 'Invalid visitor token'}, status=status.HTTP_403_FORBIDDEN)

    if conv.status == 'Closed':
        conv.status = 'Open'
        conv.save(update_fields=['status'])

    msg = ChatMessage.objects.create(
        conversation=conv,
        sender_type='visitor',
        message=message_text,
    )
    _broadcast(
        f'chat_{conv.conversation_id}',
        'chat_event',
        {
            'type': 'chat.message',
            'id': msg.id,
            'conversation_id': str(conv.conversation_id),
            'sender_type': 'visitor',
            'message': msg.message,
            'created_at': msg.created_at.isoformat(),
        },
    )
    notif = SalesNotification.objects.create(
        website=conv.website,
        event_type='chat_message',
        title=f'New chat message from {conv.website.domain}',
        message=message_text[:120],
        session_id=conv.session.session_id if conv.session else '',
    )
    _broadcast(
        'sales_team_notifications',
        'sales_notification',
        {
            'type': 'sales.notification',
            'id': notif.id,
            'website_id': conv.website_id,
            'website_name': conv.website.name,
            'domain': conv.website.domain,
            'event_type': 'chat_message',
            'title': notif.title,
            'message': notif.message,
            'conversation_id': str(conv.conversation_id),
            'created_at': notif.created_at.isoformat(),
        },
    )
    return Response({'id': msg.id, 'created_at': msg.created_at.isoformat()}, status=status.HTTP_201_CREATED)


@api_view(['GET'])
def chat_conversations_list_view(request):
    status_filter = request.query_params.get('status')
    qs = ChatConversation.objects.select_related('website', 'assigned_to', 'session').all()
    if status_filter:
        qs = qs.filter(status=status_filter)

    rows = []
    for c in qs[:100]:
        last_msg = c.messages.last()
        rows.append({
            'conversation_id': str(c.conversation_id),
            'website_id': c.website_id,
            'website_name': c.website.name,
            'domain': c.website.domain,
            'visitor_name': c.visitor_name,
            'status': c.status,
            'assigned_to': c.assigned_to_id,
            'assigned_to_name': c.assigned_to.username if c.assigned_to else '',
            'internal_notes': c.internal_notes,
            'last_message': last_msg.message if last_msg else '',
            'landing_page': c.session.landing_page if c.session else '/',
            'source': f'{c.session.source} / {c.session.medium}' if c.session else 'direct',
            'updated_at': c.updated_at.isoformat(),
        })
    return Response(rows)


@api_view(['GET', 'PATCH'])
@authentication_classes([])
@permission_classes([AllowAny])
def chat_conversation_detail_view(request, conversation_id):
    if not settings.DEBUG and not _get_current_user(request):
        return Response({'error': 'Authentication required'}, status=status.HTTP_403_FORBIDDEN)
    conv = get_object_or_404(ChatConversation.objects.select_related('website', 'session', 'assigned_to'), conversation_id=conversation_id)
    if request.method == 'PATCH':
        if 'status' in request.data:
            conv.status = request.data['status']
        if 'assigned_to' in request.data:
            conv.assigned_to_id = request.data['assigned_to'] or None
        if 'internal_notes' in request.data:
            conv.internal_notes = request.data['internal_notes']
        conv.save()
        return Response({'status': conv.status, 'assigned_to': conv.assigned_to_id, 'internal_notes': conv.internal_notes})

    msgs = [
        {
            'id': m.id,
            'sender_type': m.sender_type,
            'sender_name': m.sender_user.username if m.sender_user else conv.visitor_name,
            'message': m.message,
            'created_at': m.created_at.isoformat(),
        }
        for m in conv.messages.all()
    ]
    return Response({
        'conversation_id': str(conv.conversation_id),
        'website_name': conv.website.name,
        'domain': conv.website.domain,
        'visitor_name': conv.visitor_name,
        'status': conv.status,
        'assigned_to': conv.assigned_to_id,
        'assigned_to_name': conv.assigned_to.username if conv.assigned_to else '',
        'internal_notes': conv.internal_notes,
        'messages': msgs,
    })


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def chat_agent_reply_view(request, conversation_id):
    if not settings.DEBUG and not _get_current_user(request):
        return Response({'error': 'Authentication required'}, status=status.HTTP_403_FORBIDDEN)
    conv = get_object_or_404(ChatConversation, conversation_id=conversation_id)
    text = str(request.data.get('message', '')).strip()[:2000]
    if not text:
        return Response({'error': 'message is required'}, status=status.HTTP_400_BAD_REQUEST)

    user = _get_current_user(request)
    if conv.status == 'New':
        conv.status = 'Open'
    if user and not conv.assigned_to_id:
        conv.assigned_to = user
    conv.save()

    msg = ChatMessage.objects.create(
        conversation=conv,
        sender_type='agent',
        sender_user=user,
        message=text,
    )
    _broadcast(
        f'chat_{conv.conversation_id}',
        'chat_event',
        {
            'type': 'chat.message',
            'id': msg.id,
            'conversation_id': str(conv.conversation_id),
            'sender_type': 'agent',
            'sender_name': user.username if user else 'Sales Team',
            'message': msg.message,
            'created_at': msg.created_at.isoformat(),
        },
    )
    return Response({
        'id': msg.id,
        'sender_type': 'agent',
        'sender_name': user.username if user else 'Sales Team',
        'message': msg.message,
        'created_at': msg.created_at.isoformat(),
    }, status=status.HTTP_201_CREATED)
