"""
PostgreSQL Database Models (tracker/models.py)
----------------------------------------------
Defines all database tables for Website Tracker:
- Website & TrackingConfiguration : Registry of all 35 sites + GA4/GTM/GSC/Clarity IDs
- VisitorSession, LiveVisitorState, VisitorEvent : First-party live & historical visitor tracking
- Lead, LeadEvent, EmailDeliveryLog : Captured form leads & email alerts
- ChatConversation, ChatMessage : Real-time customer chat widget
- SalesNotification, ActivityLog : Sales alerts & audit trail
- ExternalAnalyticsSnapshot, GoogleOAuthCredential : Cached Google/Clarity API data & encrypted OAuth token
"""

import uuid
from django.conf import settings
from django.db import models


class Website(models.Model):
    STATUS_CHOICES = [
        ('Live', 'Live'),
        ('Down', 'Down'),
        ('Checking', 'Checking'),
        ('Unknown', 'Unknown'),
    ]

    name = models.CharField(max_length=150)
    domain = models.CharField(max_length=255, unique=True)
    slug = models.SlugField(max_length=160, unique=True, null=True, blank=True)
    url = models.URLField(max_length=500)
    language = models.CharField(max_length=50, default='English')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Unknown')
    http_status_code = models.IntegerField(null=True, blank=True)
    response_time = models.IntegerField(null=True, blank=True, help_text='Response time in ms')
    consecutive_failures = models.PositiveIntegerField(default=0)
    last_checked = models.DateTimeField(null=True, blank=True)
    last_successful_check = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['id']

    def save(self, *args, **kwargs):
        if not self.slug and self.domain:
            self.slug = self.domain.lower().replace('.', '-')
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.name} ({self.domain})'


def default_notification_rules():
    return {
        'new_visitor': True,
        'page_view': False,
        'button_click': True,
        'confirmed_lead': True,
        'lead_intent_click': True,
        'chat_message': True,
    }


class TrackingConfiguration(models.Model):
    website = models.ForeignKey(
        Website,
        on_delete=models.CASCADE,
        related_name='tracking_configs',
    )
    public_tracking_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    allowed_origins = models.TextField(blank=True, default='')
    gtm_account_id = models.CharField(max_length=64, blank=True, default='')
    gtm_container_id = models.CharField(max_length=64, blank=True, default='')
    ga4_property_id = models.CharField(max_length=64, blank=True, default='')
    ga4_measurement_id = models.CharField(max_length=64, blank=True, default='')
    gsc_site_url = models.CharField(max_length=500, blank=True, default='')
    clarity_project_id = models.CharField(max_length=64, blank=True, default='')
    clarity_api_token_env = models.CharField(max_length=100, blank=True, default='CLARITY_API_TOKEN')
    clarity_dashboard_url = models.URLField(max_length=500, blank=True, default='')
    tracking_enabled = models.BooleanField(default=True)
    visitor_tracking_enabled = models.BooleanField(default=True)
    lead_tracking_enabled = models.BooleanField(default=True)
    chat_enabled = models.BooleanField(default=True)
    email_notifications_enabled = models.BooleanField(default=True)
    notification_rules = models.JSONField(default=default_notification_rules, blank=True)
    last_received_event_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def connection_status(self) -> str:
        if self.last_received_event_at:
            return 'Connected'
        has_core = bool(self.gtm_container_id and self.ga4_property_id and self.ga4_measurement_id)
        if has_core:
            return 'Configured'
        if any([self.gtm_container_id, self.ga4_property_id, self.ga4_measurement_id, self.clarity_project_id]):
            return 'Partial'
        return 'Ready'

    def __str__(self):
        return f'Tracking for {self.website.domain}'


class AnalyticsDaily(models.Model):
    website = models.ForeignKey(
        Website,
        on_delete=models.CASCADE,
        related_name='daily_analytics',
    )
    date = models.DateField()
    visitors = models.PositiveIntegerField(default=0)
    active_users = models.PositiveIntegerField(default=0)
    page_views = models.PositiveIntegerField(default=0)
    button_clicks = models.PositiveIntegerField(default=0)
    leads = models.PositiveIntegerField(default=0)
    intent_clicks = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('website', 'date')
        ordering = ['-date']

    def __str__(self):
        return f'{self.website.domain} - {self.date}'


class LeadEvent(models.Model):
    CONFIRMED_TYPES = {
        'Contact Form',
        'Enquiry Form',
        'Request a Quote',
        'Appointment Request',
        'Confirmed Lead',
    }

    EVENT_CHOICES = [
        ('Contact Form', 'Contact Form'),
        ('Enquiry Form', 'Enquiry Form'),
        ('Request a Quote', 'Request a Quote'),
        ('Appointment Request', 'Appointment Request'),
        ('Confirmed Lead', 'Confirmed Lead'),
        ('Phone Click', 'Phone Click'),
        ('WhatsApp Click', 'WhatsApp Click'),
        ('Email Click', 'Email Click'),
    ]

    website = models.ForeignKey(
        Website,
        on_delete=models.CASCADE,
        related_name='lead_events',
    )
    event_type = models.CharField(max_length=50, choices=EVENT_CHOICES)
    is_confirmed_lead = models.BooleanField(default=False)
    landing_page = models.CharField(max_length=255, blank=True, default='/')
    source = models.CharField(max_length=100, blank=True, default='direct')
    medium = models.CharField(max_length=100, blank=True, default='(none)')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        self.is_confirmed_lead = self.event_type in self.CONFIRMED_TYPES
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.website.domain} - {self.event_type}'


class ActivityLog(models.Model):
    CATEGORY_CHOICES = [
        ('Uptime', 'Uptime'),
        ('Lead', 'Lead'),
        ('Tracking', 'Tracking'),
        ('Website', 'Website'),
        ('Settings', 'Settings'),
    ]

    website = models.ForeignKey(
        Website,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activity_logs',
    )
    website_name = models.CharField(max_length=150)
    action = models.CharField(max_length=200)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default='Website')
    actor = models.CharField(max_length=100, default='System')
    details = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.website_name}: {self.action}'


class VisitorSession(models.Model):
    website = models.ForeignKey(Website, on_delete=models.CASCADE, related_name='visitor_sessions')
    session_id = models.CharField(max_length=64, unique=True, db_index=True)
    visitor_token = models.CharField(max_length=64, db_index=True)
    landing_page = models.CharField(max_length=500, blank=True, default='/')
    referrer = models.CharField(max_length=500, blank=True, default='')
    source = models.CharField(max_length=100, blank=True, default='direct')
    medium = models.CharField(max_length=100, blank=True, default='(none)')
    device_type = models.CharField(max_length=40, blank=True, default='Desktop')
    browser = models.CharField(max_length=60, blank=True, default='Unknown')
    os = models.CharField(max_length=60, blank=True, default='Unknown')
    country = models.CharField(max_length=80, blank=True, default='')
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-last_seen']
        indexes = [
            models.Index(fields=['website', '-last_seen']),
        ]

    def __str__(self):
        return f'{self.website.domain} ({self.session_id[:8]})'


class LiveVisitorState(models.Model):
    STATUS_CHOICES = [
        ('Active', 'Active'),
        ('Idle', 'Idle'),
        ('Offline', 'Offline'),
    ]

    session = models.OneToOneField(VisitorSession, on_delete=models.CASCADE, related_name='live_state')
    website = models.ForeignKey(Website, on_delete=models.CASCADE, related_name='live_visitors')
    current_page = models.CharField(max_length=500, blank=True, default='/')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Active', db_index=True)
    last_heartbeat = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ['-last_heartbeat']

    def __str__(self):
        return f'{self.website.domain} [{self.status}] {self.current_page}'


class VisitorEvent(models.Model):
    website = models.ForeignKey(Website, on_delete=models.CASCADE, related_name='visitor_events')
    session = models.ForeignKey(VisitorSession, on_delete=models.CASCADE, related_name='events')
    event_id = models.CharField(max_length=80, unique=True)
    event_type = models.CharField(max_length=60, db_index=True)
    page_url = models.CharField(max_length=500, blank=True, default='/')
    page_title = models.CharField(max_length=255, blank=True, default='')
    element_label = models.CharField(max_length=200, blank=True, default='')
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['website', '-created_at']),
        ]

    def __str__(self):
        return f'{self.website.domain}: {self.event_type}'


class VisitorConsent(models.Model):
    session = models.OneToOneField(VisitorSession, on_delete=models.CASCADE, related_name='consent')
    analytics_consent = models.BooleanField(default=True)
    chat_consent = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)


class Lead(models.Model):
    STATUS_CHOICES = [
        ('New', 'New'),
        ('Contacted', 'Contacted'),
        ('Follow-up', 'Follow-up'),
        ('Qualified', 'Qualified'),
        ('Converted', 'Converted'),
        ('Lost', 'Lost'),
    ]

    website = models.ForeignKey(Website, on_delete=models.CASCADE, related_name='leads_crm')
    session = models.ForeignKey(VisitorSession, on_delete=models.SET_NULL, null=True, blank=True, related_name='leads')
    event_id = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=150, blank=True, default='')
    email = models.EmailField(blank=True, default='')
    phone = models.CharField(max_length=50, blank=True, default='')
    form_type = models.CharField(max_length=80, default='Contact Form')
    landing_page = models.CharField(max_length=500, blank=True, default='/')
    source = models.CharField(max_length=100, blank=True, default='direct')
    medium = models.CharField(max_length=100, blank=True, default='(none)')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='New', db_index=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_leads',
    )
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Lead #{self.id} - {self.website.domain} ({self.form_type})'


class EmailDeliveryLog(models.Model):
    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Sent', 'Sent'),
        ('Failed', 'Failed'),
    ]

    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name='email_logs')
    recipient = models.EmailField()
    subject = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Pending')
    error_message = models.TextField(blank=True, default='')
    attempts = models.PositiveIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class ChatConversation(models.Model):
    STATUS_CHOICES = [
        ('New', 'New'),
        ('Open', 'Open'),
        ('Closed', 'Closed'),
    ]

    website = models.ForeignKey(Website, on_delete=models.CASCADE, related_name='chat_conversations')
    session = models.ForeignKey(VisitorSession, on_delete=models.SET_NULL, null=True, blank=True, related_name='conversations')
    conversation_id = models.UUIDField(default=uuid.uuid4, unique=True, db_index=True)
    visitor_token = models.CharField(max_length=64, db_index=True)
    visitor_name = models.CharField(max_length=120, blank=True, default='Visitor')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='New', db_index=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_conversations',
    )
    internal_notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ['-updated_at']


class ChatMessage(models.Model):
    SENDER_CHOICES = [
        ('visitor', 'visitor'),
        ('agent', 'agent'),
    ]

    conversation = models.ForeignKey(ChatConversation, on_delete=models.CASCADE, related_name='messages')
    sender_type = models.CharField(max_length=20, choices=SENDER_CHOICES)
    sender_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='chat_messages',
    )
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['created_at']


class SalesNotification(models.Model):
    website = models.ForeignKey(Website, on_delete=models.CASCADE, related_name='sales_notifications')
    event_type = models.CharField(max_length=60, db_index=True)
    title = models.CharField(max_length=200)
    message = models.TextField()
    page_url = models.CharField(max_length=500, blank=True, default='')
    session_id = models.CharField(max_length=64, blank=True, default='')
    visitor_source = models.CharField(max_length=120, blank=True, default='')
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']


class NotificationReadStatus(models.Model):
    notification = models.ForeignKey(SalesNotification, on_delete=models.CASCADE, related_name='read_statuses')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notification_reads')
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('notification', 'user')


class ExternalAnalyticsSnapshot(models.Model):
    PROVIDER_CHOICES = [
        ('ga4', 'Google Analytics 4'),
        ('gtm', 'Google Tag Manager'),
        ('gsc', 'Google Search Console'),
        ('clarity', 'Microsoft Clarity'),
    ]

    website = models.ForeignKey(
        Website,
        on_delete=models.CASCADE,
        related_name='external_snapshots',
    )
    provider = models.CharField(max_length=20, choices=PROVIDER_CHOICES, db_index=True)
    date_range_key = models.CharField(max_length=40, default='30d')
    start_date = models.CharField(max_length=32, blank=True, default='')
    end_date = models.CharField(max_length=32, blank=True, default='')
    status = models.CharField(max_length=30, default='Pending')
    connected = models.BooleanField(default=False)
    error_message = models.TextField(blank=True, default='')
    payload = models.JSONField(default=dict, blank=True)
    fetched_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        unique_together = ('website', 'provider', 'date_range_key', 'start_date', 'end_date')
        ordering = ['-fetched_at']

    def __str__(self):
        return f'{self.website.domain} [{self.provider}] ({self.date_range_key})'


class GoogleOAuthCredential(models.Model):
    account_email = models.EmailField(unique=True)
    encrypted_refresh_token = models.TextField(blank=True, default='')
    scopes = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Google OAuth ({self.account_email})'


class IntegrationSyncHistory(models.Model):
    PROVIDER_CHOICES = ExternalAnalyticsSnapshot.PROVIDER_CHOICES

    website = models.ForeignKey(
        Website,
        on_delete=models.CASCADE,
        related_name='sync_history',
    )
    provider = models.CharField(max_length=20, choices=PROVIDER_CHOICES, db_index=True)
    date_range_key = models.CharField(max_length=40, default='30d')
    status = models.CharField(max_length=30, default='Error', db_index=True)
    connected = models.BooleanField(default=False)
    error_message = models.TextField(blank=True, default='')
    triggered_by = models.CharField(max_length=40, default='api')
    synced_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-synced_at']

    def __str__(self):
        return f'{self.website.domain} [{self.provider}] {self.status} @ {self.synced_at}'
