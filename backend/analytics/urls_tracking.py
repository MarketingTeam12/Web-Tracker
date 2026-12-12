from django.urls import path
from .views import tracking_views

urlpatterns = [
    path('pageview/', tracking_views.tracking_pageview_view, name='tracking-pageview'),
    path('heartbeat/', tracking_views.tracking_heartbeat_view, name='tracking-heartbeat'),
    path('button-click/', tracking_views.tracking_button_click_view, name='tracking-button-click'),
    path('form-submit/', tracking_views.tracking_form_submit_view, name='tracking-form-submit'),
    path('session-end/', tracking_views.tracking_session_end_view, name='tracking-session-end'),
    path('live-visitors/', tracking_views.tracking_live_visitors_view, name='tracking-live-visitors'),
    path('activity/', tracking_views.tracking_activity_view, name='tracking-activity'),
    path('overview/', tracking_views.tracking_overview_view, name='tracking-overview'),
    path('website/<str:website_id>/', tracking_views.tracking_website_detail_view, name='tracking-website-detail'),
    path('website/<str:website_id>/buttons/', tracking_views.tracking_website_buttons_view, name='tracking-website-buttons'),
    path('website/<str:website_id>/pages/', tracking_views.tracking_website_pages_view, name='tracking-website-pages'),
]
