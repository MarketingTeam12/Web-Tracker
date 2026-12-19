from datetime import timedelta
from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers
from .models import ActivityLog, AnalyticsDaily, LeadEvent, TrackingConfiguration, Website


class TrackingConfigurationSerializer(serializers.ModelSerializer):
    connection_status = serializers.ReadOnlyField()

    class Meta:
        model = TrackingConfiguration
        fields = [
            'id',
            'public_tracking_id',
            'allowed_origins',
            'gtm_account_id',
            'gtm_container_id',
            'ga4_property_id',
            'ga4_measurement_id',
            'gsc_site_url',
            'clarity_project_id',
            'clarity_dashboard_url',
            'tracking_enabled',
            'visitor_tracking_enabled',
            'lead_tracking_enabled',
            'chat_enabled',
            'email_notifications_enabled',
            'notification_rules',
            'last_received_event_at',
            'connection_status',
            'updated_at',
        ]
        read_only_fields = ['public_tracking_id', 'last_received_event_at', 'updated_at']


class WebsiteSerializer(serializers.ModelSerializer):
    tracking = serializers.SerializerMethodField()
    visitors = serializers.SerializerMethodField()
    live_users = serializers.SerializerMethodField()
    page_views = serializers.SerializerMethodField()
    button_clicks = serializers.SerializerMethodField()
    leads = serializers.SerializerMethodField()
    intent_clicks = serializers.SerializerMethodField()

    class Meta:
        model = Website
        fields = [
            'id',
            'name',
            'domain',
            'slug',
            'url',
            'language',
            'status',
            'http_status_code',
            'response_time',
            'consecutive_failures',
            'last_checked',
            'last_successful_check',
            'visitors',
            'live_users',
            'page_views',
            'button_clicks',
            'leads',
            'intent_clicks',
            'tracking',
            'created_at',
            'updated_at',
        ]

    def get_tracking(self, obj):
        config = obj.tracking_configs.first()
        if not config:
            config = TrackingConfiguration.objects.create(website=obj)
        return TrackingConfigurationSerializer(config).data

    def _agg(self, obj):
        if not hasattr(obj, '_cached_agg'):
            obj._cached_agg = obj.daily_analytics.aggregate(
                visitors=Sum('visitors'),
                live_users=Sum('active_users'),
                page_views=Sum('page_views'),
                button_clicks=Sum('button_clicks'),
                leads=Sum('leads'),
                intent_clicks=Sum('intent_clicks'),
            )
        return obj._cached_agg

    def get_visitors(self, obj):
        daily = self._agg(obj)['visitors'] or 0
        sessions = obj.visitor_sessions.count()
        page_views = self.get_page_views(obj)
        return min(max(daily, sessions), page_views)

    def get_live_users(self, obj):
        cutoff = timezone.now() - timedelta(seconds=60)
        return obj.live_visitors.filter(status='Active', last_heartbeat__gte=cutoff).count()

    def get_page_views(self, obj):
        daily = self._agg(obj)['page_views'] or 0
        events = obj.visitor_events.filter(event_type='page_view').count()
        return max(daily, events)

    def get_button_clicks(self, obj):
        daily = self._agg(obj)['button_clicks'] or 0
        events = obj.visitor_events.filter(
            event_type__in=['button_click', 'phone_click', 'whatsapp_click', 'email_click']
        ).count()
        return max(daily, events)

    def get_leads(self, obj):
        daily = self._agg(obj)['leads'] or 0
        crm_leads = obj.leads_crm.count()
        lead_events = obj.lead_events.filter(is_confirmed_lead=True).count()
        return max(daily, crm_leads, lead_events)

    def get_intent_clicks(self, obj):
        daily = self._agg(obj)['intent_clicks'] or 0
        intent = obj.visitor_events.filter(
            event_type__in=['phone_click', 'whatsapp_click', 'email_click']
        ).count()
        return max(daily, intent)


class AnalyticsDailySerializer(serializers.ModelSerializer):
    class Meta:
        model = AnalyticsDaily
        fields = ['id', 'website', 'date', 'visitors', 'active_users', 'page_views', 'button_clicks', 'leads', 'intent_clicks']


class LeadEventSerializer(serializers.ModelSerializer):
    website_name = serializers.CharField(source='website.name', read_only=True)
    domain = serializers.CharField(source='website.domain', read_only=True)

    class Meta:
        model = LeadEvent
        fields = [
            'id',
            'website',
            'website_name',
            'domain',
            'event_type',
            'is_confirmed_lead',
            'landing_page',
            'source',
            'medium',
            'created_at',
        ]
        read_only_fields = ['is_confirmed_lead', 'created_at']


class ActivityLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivityLog
        fields = ['id', 'website', 'website_name', 'action', 'category', 'actor', 'details', 'created_at']
