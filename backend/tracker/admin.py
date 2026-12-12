from django.contrib import admin
from .models import ActivityLog, AnalyticsDaily, LeadEvent, TrackingConfiguration, Website

admin.site.register(Website)
admin.site.register(TrackingConfiguration)
admin.site.register(AnalyticsDaily)
admin.site.register(LeadEvent)
admin.site.register(ActivityLog)
