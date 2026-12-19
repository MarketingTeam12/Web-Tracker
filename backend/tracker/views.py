from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from .models import (
    ActivityLog,
    AnalyticsDaily,
    Lead,
    LeadEvent,
    LiveVisitorState,
    TrackingConfiguration,
    VisitorEvent,
    VisitorSession,
    Website,
)
from .permissions import IsDeveloperOrReadOnly
from .serializers import (
    ActivityLogSerializer,
    AnalyticsDailySerializer,
    LeadEventSerializer,
    TrackingConfigurationSerializer,
    WebsiteSerializer,
)
from .services import check_website_uptime

CLICK_EVENT_TYPES = ['heatmap_click', 'button_click', 'phone_click', 'whatsapp_click', 'email_click']
BUTTON_CLICK_EVENT_TYPES = ['button_click', 'phone_click', 'whatsapp_click', 'email_click']

RAW_TAG_LABELS = {
    'button': 'Button',
    'a': 'Link',
    'div': 'Content Section',
    'section': 'Content Section',
    'article': 'Content Section',
    'li': 'List Item',
    'ul': 'Navigation / List',
    'ol': 'Navigation / List',
    'svg': 'Icon',
    'path': 'Icon',
    'i': 'Icon',
    'img': 'Image',
    'input': 'Input Field',
    'textarea': 'Text Field',
    'select': 'Dropdown',
    'form': 'Form',
    'html': 'Page Element',
    'body': 'Page Element',
    'span': 'Text Element',
    'p': 'Paragraph Text',
    'h1': 'Heading',
    'h2': 'Heading',
    'h3': 'Heading',
    'h4': 'Heading',
    'nav': 'Navigation Menu',
    'header': 'Header Section',
    'footer': 'Footer Section',
    'area': 'Other Page Element',
}


def _friendly_element_label(raw_label: str, metadata: dict | None = None, event_type: str = '') -> str:
    """Convert raw HTML tags/selectors into business-friendly labels without inventing context."""
    meta = metadata if isinstance(metadata, dict) else {}
    for key in ('aria_label', 'title', 'text', 'button_id'):
        cand = str(meta.get(key) or '').strip()
        if cand and cand.lower() not in RAW_TAG_LABELS and not cand.startswith('M') and len(cand) <= 80:
            return cand.replace('-', ' ').replace('_', ' ').title() if key == 'button_id' else cand

    clean = (raw_label or '').strip()
    lower = clean.lower()
    if lower in RAW_TAG_LABELS:
        return RAW_TAG_LABELS[lower]
    if not clean or lower == 'heatmap_click':
        return 'Other Page Element'
    if clean.startswith('<') or 'path d=' in lower or len(clean) > 90 or ('>' in clean and '.' in clean):
        return 'Other Page Element'
    if event_type == 'whatsapp_click' and lower == 'whatsapp':
        return 'WhatsApp Contact'
    return clean


class WebsiteListCreateView(generics.ListCreateAPIView):
    queryset = Website.objects.all()
    serializer_class = WebsiteSerializer
    permission_classes = [IsDeveloperOrReadOnly]

    def perform_create(self, serializer):
        website = serializer.save()
        TrackingConfiguration.objects.get_or_create(website=website)
        ActivityLog.objects.create(
            website=website,
            website_name=website.name,
            action='Website Added',
            category='Website',
            actor=self.request.headers.get('X-User-Role', 'Developer'),
            details=f'Added {website.domain} ({website.language}).',
        )


class WebsiteDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Website.objects.all()
    serializer_class = WebsiteSerializer
    permission_classes = [IsDeveloperOrReadOnly]

    def perform_update(self, serializer):
        website = serializer.save()
        ActivityLog.objects.create(
            website=website,
            website_name=website.name,
            action='Website Updated',
            category='Website',
            actor=self.request.headers.get('X-User-Role', 'Developer'),
            details=f'Updated details for {website.domain}.',
        )

    def perform_destroy(self, instance):
        ActivityLog.objects.create(
            website_name=instance.name,
            action='Website Deleted',
            category='Website',
            actor=self.request.headers.get('X-User-Role', 'Developer'),
            details=f'Removed {instance.domain}.',
        )
        instance.delete()


@api_view(['POST'])
@permission_classes([IsDeveloperOrReadOnly])
def check_website_status_view(request, pk):
    website = get_object_or_404(Website, pk=pk)
    actor = request.headers.get('X-User-Role', 'Developer')
    updated = check_website_uptime(website, actor=actor)
    return Response(WebsiteSerializer(updated).data)


@api_view(['POST'])
@permission_classes([IsDeveloperOrReadOnly])
def check_all_websites_view(request):
    actor = request.headers.get('X-User-Role', 'Developer')
    websites = list(Website.objects.all())
    with ThreadPoolExecutor(max_workers=8) as pool:
        updated_sites = list(pool.map(lambda w: check_website_uptime(w, actor=actor), websites))
    return Response(WebsiteSerializer(updated_sites, many=True).data)


@api_view(['PUT', 'PATCH'])
@permission_classes([IsDeveloperOrReadOnly])
def update_tracking_view(request, pk):
    website = get_object_or_404(Website, pk=pk)
    config, _ = TrackingConfiguration.objects.get_or_create(website=website)
    serializer = TrackingConfigurationSerializer(config, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    ActivityLog.objects.create(
        website=website,
        website_name=website.name,
        action='Tracking Configuration Saved',
        category='Tracking',
        actor=request.headers.get('X-User-Role', 'Developer'),
        details=f'Connection status: {config.connection_status}.',
    )
    return Response(serializer.data)


def _resolve_date_bounds(request):
    preset = (request.query_params.get('date_range') or request.query_params.get('preset') or '30d').strip().lower()
    today = timezone.localdate()
    if preset == 'today':
        return today, today, preset
    if preset == 'yesterday':
        y = today - timedelta(days=1)
        return y, y, preset
    if preset == '7d':
        return today - timedelta(days=6), today, preset
    if preset == 'month':
        return today.replace(day=1), today, preset
    if preset == 'custom':
        s_raw = (request.query_params.get('start_date') or '').strip()
        e_raw = (request.query_params.get('end_date') or '').strip()
        try:
            s_d = date.fromisoformat(s_raw) if s_raw else today - timedelta(days=29)
            e_d = date.fromisoformat(e_raw) if e_raw else today
            return s_d, e_d, preset
        except ValueError:
            pass
    return today - timedelta(days=29), today, '30d'


@api_view(['GET'])
def dashboard_summary_view(request):
    from analytics.services.live_tracking_service import get_live_visitors as get_redis_live, get_storage_backend_name

    start_date, end_date, preset = _resolve_date_bounds(request)
    website_id = request.query_params.get('website_id')

    websites = Website.objects.all()
    events_qs = VisitorEvent.objects.filter(created_at__date__gte=start_date, created_at__date__lte=end_date)
    sessions_qs = VisitorSession.objects.filter(first_seen__date__gte=start_date, first_seen__date__lte=end_date)
    leads_qs = Lead.objects.filter(created_at__date__gte=start_date, created_at__date__lte=end_date)
    daily_qs = AnalyticsDaily.objects.filter(date__gte=start_date, date__lte=end_date)

    if website_id:
        events_qs = events_qs.filter(website_id=website_id)
        sessions_qs = sessions_qs.filter(website_id=website_id)
        leads_qs = leads_qs.filter(website_id=website_id)
        daily_qs = daily_qs.filter(website_id=website_id)

    agg = daily_qs.aggregate(
        total_visitors=Sum('visitors'),
        page_views=Sum('page_views'),
        button_clicks=Sum('button_clicks'),
        total_leads=Sum('leads'),
        intent_clicks=Sum('intent_clicks'),
    )

    event_page_views = events_qs.filter(event_type='page_view').count()
    event_button_clicks = events_qs.filter(event_type__in=BUTTON_CLICK_EVENT_TYPES).count()
    event_intent_clicks = events_qs.filter(
        event_type__in=['phone_click', 'whatsapp_click', 'email_click']
    ).count()
    session_visitors = sessions_qs.count()
    confirmed_leads = leads_qs.count()

    cutoff = timezone.now() - timedelta(seconds=60)
    LiveVisitorState.objects.filter(status__in=['Active', 'Idle'], last_heartbeat__lt=cutoff).update(status='Offline')
    active_sessions = set(
        LiveVisitorState.objects.filter(status='Active', last_heartbeat__gte=cutoff)
        .values_list('session__session_id', flat=True)
    )
    for rv in get_redis_live():
        if rv.get('status') in ('Online', 'Active') and rv.get('session_id'):
            active_sessions.add(rv['session_id'])

    daily_rows = list(
        events_qs.filter(event_type='page_view')
        .annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(page_views=Count('id'), visitors=Count('session_id', distinct=True))
        .order_by('day')
    )
    daily_trend = [
        {
            'date': r['day'].isoformat() if r['day'] else '',
            'page_views': r['page_views'],
            'visitors': r['visitors'],
        }
        for r in daily_rows
    ]

    event_pv_by_site = {
        r['website_id']: r
        for r in events_qs.filter(event_type='page_view')
        .values('website_id', 'website__name', 'website__domain')
        .annotate(page_views=Count('id'))
    }
    session_by_site = {
        r['website_id']: r
        for r in sessions_qs.values('website_id', 'website__name', 'website__domain')
        .annotate(visitors=Count('id'))
    }
    daily_by_site = {
        r['website_id']: r
        for r in daily_qs.values('website_id', 'website__name', 'website__domain')
        .annotate(page_views=Sum('page_views'), visitors=Sum('visitors'))
    }
    site_ids = set(event_pv_by_site.keys()) | set(session_by_site.keys()) | set(daily_by_site.keys())
    by_website_rows = []
    for sid in site_ids:
        ev_row = event_pv_by_site.get(sid) or {}
        ses_row = session_by_site.get(sid) or {}
        day_row = daily_by_site.get(sid) or {}
        site_pvs = max(day_row.get('page_views') or 0, ev_row.get('page_views') or 0)
        site_visitors = min(max(day_row.get('visitors') or 0, ses_row.get('visitors') or 0), site_pvs)
        by_website_rows.append({
            'website_id': sid,
            'website__name': ev_row.get('website__name') or ses_row.get('website__name') or day_row.get('website__name') or '',
            'website__domain': ev_row.get('website__domain') or ses_row.get('website__domain') or day_row.get('website__domain') or '',
            'page_views': site_pvs,
            'visitors': site_visitors,
        })
    by_website_rows = sorted(
        by_website_rows,
        key=lambda r: (r['page_views'], r['visitors']),
        reverse=True,
    )[:10]

    total_page_views = max(agg['page_views'] or 0, event_page_views)
    total_visitors = min(max(agg['total_visitors'] or 0, session_visitors), total_page_views)

    return Response(
        {
            'preset': preset,
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat(),
            'total_websites': websites.count(),
            'live_websites': websites.filter(status='Live').count(),
            'down_websites': websites.filter(status='Down').count(),
            'unknown_websites': websites.filter(status='Unknown').count(),
            'total_visitors': total_visitors,
            'live_users': len(active_sessions),
            'page_views': total_page_views,
            'button_clicks': max(agg['button_clicks'] or 0, event_button_clicks),
            'total_leads': max(agg['total_leads'] or 0, confirmed_leads),
            'intent_clicks': max(agg['intent_clicks'] or 0, event_intent_clicks),
            'daily_trend': daily_trend,
            'page_views_by_website': [
                {
                    'website_id': r['website_id'],
                    'website_name': r['website__name'],
                    'domain': r['website__domain'],
                    'page_views': r['page_views'],
                    'visitors': r['visitors'],
                }
                for r in by_website_rows
            ],
            'storage_backend': get_storage_backend_name(),
        }
    )


@api_view(['GET'])
def website_analytics_view(request, pk):
    website = get_object_or_404(Website, pk=pk)
    start_date, end_date, preset = _resolve_date_bounds(request)

    rows = AnalyticsDaily.objects.filter(website=website, date__gte=start_date, date__lte=end_date).order_by('date')
    events_qs = website.visitor_events.filter(created_at__date__gte=start_date, created_at__date__lte=end_date)

    top_pages = list(
        events_qs.filter(event_type='page_view')
        .values('page_url')
        .annotate(
            views=Count('id'),
            unique_visitors=Count('session__visitor_token', distinct=True),
            sessions=Count('session_id', distinct=True),
        )
        .order_by('-views')[:20]
    )
    click_qs = events_qs.filter(event_type__in=CLICK_EVENT_TYPES)
    total_button_clicks = click_qs.count()
    intent_clicks = events_qs.filter(
        event_type__in=['phone_click', 'whatsapp_click', 'email_click']
    ).count()

    btn_counts: dict[str, dict] = {}
    page_counts: dict[str, int] = {}
    for ev in click_qs.only('event_type', 'element_label', 'page_url', 'metadata', 'session_id'):
        friendly = _friendly_element_label(ev.element_label, ev.metadata, ev.event_type)
        entry = btn_counts.setdefault(friendly, {'label': friendly, 'clicks': 0, 'sessions': set(), 'page_url': ev.page_url})
        entry['clicks'] += 1
        if ev.session_id:
            entry['sessions'].add(ev.session_id)
        pg = ev.page_url or '/'
        page_counts[pg] = page_counts.get(pg, 0) + 1

    button_breakdown = [
        {
            'label': item['label'],
            'clicks': item['clicks'],
            'unique_visitors': len(item['sessions']),
            'page_url': item['page_url'],
        }
        for item in sorted(btn_counts.values(), key=lambda x: x['clicks'], reverse=True)[:15]
    ]
    most_clicked_button = button_breakdown[0] if button_breakdown else None
    page_click_breakdown = [
        {'page_url': k, 'clicks': v}
        for k, v in sorted(page_counts.items(), key=lambda x: x[1], reverse=True)[:15]
    ]
    click_trend_rows = list(
        click_qs.annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(clicks=Count('id'))
        .order_by('day')
    )
    click_trend = [
        {'date': r['day'].isoformat() if r['day'] else '', 'clicks': r['clicks']}
        for r in click_trend_rows
    ]

    button_events = [
        {
            'event_type': ev.event_type,
            'element_label': _friendly_element_label(ev.element_label, ev.metadata, ev.event_type),
            'page_url': ev.page_url,
            'created_at': ev.created_at.isoformat(),
        }
        for ev in click_qs.order_by('-created_at')[:30]
    ]

    return Response(
        {
            'preset': preset,
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat(),
            'website': WebsiteSerializer(website).data,
            'total_page_views': events_qs.filter(event_type='page_view').count(),
            'unique_visitors': events_qs.filter(event_type='page_view').values('session__visitor_token').distinct().count(),
            'total_button_clicks': total_button_clicks,
            'intent_clicks': intent_clicks,
            'most_clicked_button': most_clicked_button,
            'button_breakdown': button_breakdown,
            'click_trend': click_trend,
            'page_click_breakdown': page_click_breakdown,
            'daily': AnalyticsDailySerializer(rows, many=True).data,
            'top_pages': top_pages,
            'button_events': button_events,
        }
    )


@api_view(['GET'])
def website_visitors_view(request, pk):
    website = get_object_or_404(Website, pk=pk)
    rows = AnalyticsDaily.objects.filter(website=website).order_by('date')
    return Response(
        {
            'website_id': website.id,
            'domain': website.domain,
            'visitors': [{'date': r.date, 'visitors': r.visitors, 'active_users': r.active_users} for r in rows],
        }
    )


class LeadEventListCreateView(generics.ListCreateAPIView):
    queryset = LeadEvent.objects.select_related('website').all()
    serializer_class = LeadEventSerializer
    permission_classes = [IsDeveloperOrReadOnly]


@api_view(['GET'])
def website_leads_view(request, pk):
    website = get_object_or_404(Website, pk=pk)
    events = LeadEvent.objects.filter(website=website)
    return Response(LeadEventSerializer(events, many=True).data)


@api_view(['GET'])
def website_heatmap_view(request, pk):
    website = get_object_or_404(Website, pk=pk)
    start_date, end_date, preset = _resolve_date_bounds(request)
    page_filter = request.query_params.get('page_url', '').strip()

    qs = website.visitor_events.filter(
        event_type__in=CLICK_EVENT_TYPES,
        created_at__date__gte=start_date,
        created_at__date__lte=end_date,
    )
    pages = list(qs.values_list('page_url', flat=True).distinct()[:25])
    if page_filter:
        qs = qs.filter(page_url=page_filter)

    total_clicks = qs.count()
    points = []
    element_counts: dict[str, dict] = {}
    for ev in qs.order_by('-created_at')[:300]:
        meta = ev.metadata if isinstance(ev.metadata, dict) else {}
        friendly = _friendly_element_label(ev.element_label, meta, ev.event_type)
        raw_lbl = ev.element_label or ev.event_type
        x_pct = meta.get('x_pct')
        y_pct = meta.get('y_pct')
        if isinstance(x_pct, (int, float)) and isinstance(y_pct, (int, float)):
            points.append({
                'x_pct': x_pct,
                'y_pct': y_pct,
                'page_url': ev.page_url,
                'label': friendly,
                'raw_label': raw_lbl,
            })
        entry = element_counts.setdefault(friendly, {'label': friendly, 'raw_label': raw_lbl, 'clicks': 0})
        entry['clicks'] += 1

    top_elements = sorted(element_counts.values(), key=lambda x: x['clicks'], reverse=True)[:10]

    scroll_qs = website.visitor_events.filter(
        event_type='scroll_depth',
        created_at__date__gte=start_date,
        created_at__date__lte=end_date,
    )
    if page_filter:
        scroll_qs = scroll_qs.filter(page_url=page_filter)
    scroll_bands = {'25': 0, '50': 0, '75': 0, '100': 0}
    for ev in scroll_qs[:500]:
        meta = ev.metadata if isinstance(ev.metadata, dict) else {}
        d = str(meta.get('depth_pct', ''))
        if d in scroll_bands:
            scroll_bands[d] += 1

    return Response({
        'website_id': website.id,
        'domain': website.domain,
        'preset': preset,
        'start_date': start_date.isoformat(),
        'end_date': end_date.isoformat(),
        'pages': pages,
        'total_clicks': total_clicks,
        'points': points,
        'top_elements': top_elements,
        'scroll_bands': scroll_bands,
    })


@api_view(['GET'])
def reports_view(request):
    websites = Website.objects.all()
    return Response(WebsiteSerializer(websites, many=True).data)


@api_view(['GET'])
def activity_log_view(request):
    logs = ActivityLog.objects.all()[:100]
    return Response(ActivityLogSerializer(logs, many=True).data)


def _normalize_device_category(device_type: str, os_name: str) -> str:
    dt = (device_type or '').strip().lower()
    os_l = (os_name or '').strip().lower()
    if 'ipad' in dt or os_l == 'ipados':
        return 'iPad'
    if 'tablet' in dt:
        return 'Tablet'
    if 'laptop' in dt:
        return 'Laptop'
    if 'mobile' in dt or 'phone' in dt:
        return 'Mobile'
    if 'desktop' in dt:
        return 'Desktop'
    if os_l in ('android', 'ios'):
        return 'Mobile'
    if os_l in ('windows', 'macos', 'linux'):
        return 'Desktop'
    return 'Other'


def _format_duration_short(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    if sec < 60:
        return f'{sec}s'
    mins, rem = divmod(sec, 60)
    if mins < 60:
        return f'{mins}m {rem}s'
    hrs, mins = divmod(mins, 60)
    return f'{hrs}h {mins}m'


@api_view(['GET'])
def devices_summary_view(request):
    start_date, end_date, preset = _resolve_date_bounds(request)
    website_id = request.query_params.get('website_id')

    sessions_qs = VisitorSession.objects.filter(
        first_seen__date__gte=start_date,
        first_seen__date__lte=end_date,
    )
    if website_id and website_id != 'all':
        sessions_qs = sessions_qs.filter(website_id=website_id)

    sessions_qs = sessions_qs.annotate(
        pv_count=Count('events', filter=Q(events__event_type='page_view'), distinct=True),
        lead_count=Count('leads', distinct=True),
    )

    groups: dict[tuple[str, str], dict] = {}
    total_visitors = 0
    for s in sessions_qs.only('device_type', 'os', 'first_seen', 'last_seen'):
        category = _normalize_device_category(s.device_type, s.os)
        os_label = (s.os or '').strip()
        if os_label and os_label.lower() != 'unknown':
            device_label = f'{category} ({os_label})'
        else:
            device_label = category
        key = (device_label, category)
        entry = groups.setdefault(
            key,
            {
                'device': device_label,
                'category': category,
                'visitors': 0,
                'page_views': 0,
                'leads': 0,
                'total_duration': 0.0,
                'bounces': 0,
            },
        )
        entry['visitors'] += 1
        entry['page_views'] += s.pv_count
        entry['leads'] += s.lead_count
        if s.last_seen and s.first_seen:
            entry['total_duration'] += max(0.0, (s.last_seen - s.first_seen).total_seconds())
        if s.pv_count <= 1:
            entry['bounces'] += 1
        total_visitors += 1

    rows = []
    for entry in sorted(groups.values(), key=lambda x: x['visitors'], reverse=True):
        vis = entry['visitors']
        pct = round((vis / total_visitors) * 100, 1) if total_visitors > 0 else 0.0
        avg_sec = (entry['total_duration'] / vis) if vis > 0 else 0.0
        bounce = round((entry['bounces'] / vis) * 100, 1) if vis > 0 else 0.0
        rows.append({
            'device': entry['device'],
            'category': entry['category'],
            'visitors': vis,
            'percent': pct,
            'page_views': entry['page_views'],
            'leads': entry['leads'],
            'avg_session': _format_duration_short(avg_sec) if vis > 0 else '0s',
            'bounce_rate': f'{bounce}%',
        })

    return Response({
        'preset': preset,
        'start_date': start_date.isoformat(),
        'end_date': end_date.isoformat(),
        'total_visitors': total_visitors,
        'devices': rows,
    })
