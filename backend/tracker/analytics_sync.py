from datetime import timedelta
from django.db.models import F
from django.utils import timezone
from .models import AnalyticsDaily, LiveVisitorState


def sync_daily_metrics(
    website,
    event_type: str,
    session_created: bool = False,
    is_confirmed_lead: bool = False,
):
    """
    Atomically update PostgreSQL AnalyticsDaily counters for custom Website Tracker events.
    """
    today = timezone.localdate()
    daily, _ = AnalyticsDaily.objects.get_or_create(website=website, date=today)

    updates = {}
    if session_created:
        updates['visitors'] = F('visitors') + 1
    if event_type == 'page_view':
        updates['page_views'] = F('page_views') + 1
    elif event_type == 'button_click':
        updates['button_clicks'] = F('button_clicks') + 1
    elif event_type in ('phone_click', 'whatsapp_click', 'email_click'):
        updates['button_clicks'] = F('button_clicks') + 1
        updates['intent_clicks'] = F('intent_clicks') + 1
    if is_confirmed_lead:
        updates['leads'] = F('leads') + 1

    if updates:
        AnalyticsDaily.objects.filter(pk=daily.pk).update(**updates)

    cutoff = timezone.now() - timedelta(seconds=60)
    active_count = LiveVisitorState.objects.filter(
        website=website,
        status='Active',
        last_heartbeat__gte=cutoff,
    ).count()
    if active_count > daily.active_users:
        AnalyticsDaily.objects.filter(pk=daily.pk, active_users__lt=active_count).update(
            active_users=active_count
        )
