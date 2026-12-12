"""
Root URL Router (config/urls.py)
---------------------------------
Maps incoming HTTP paths to the right Django app:
- /tracker.js                  -> First-party tracking script (tracker/tracker_script.py)
- /test-visitor/               -> Local test page for simulating a visitor
- /api/website-traker/...      -> Website CRUD, uptime, first-party tracking, leads & chat (tracker/urls.py)
- /api/analytics/...           -> GA4, GTM, GSC, Clarity snapshots & OAuth (analytics/urls.py)
- /admin/                      -> Django admin panel
"""

from django.contrib import admin
from django.http import HttpResponse, JsonResponse
from django.urls import include, path
from analytics.views.script_views import website_tracker_js_view
from tracker.tracker_script import test_visitor_view, tracker_js_view


FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<defs><linearGradient id="wt-grad" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0%" stop-color="#2563eb"/><stop offset="100%" stop-color="#0a1630"/>'
    '</linearGradient></defs>'
    '<rect width="32" height="32" rx="8" fill="url(#wt-grad)"/>'
    '<g fill="none" stroke="#ffffff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M7 7v16a2 2 0 0 0 2 2h16"/><path d="M22 20v-5"/><path d="M17 20v-9"/><path d="M12 20v-3"/>'
    '</g></svg>'
)


def favicon_view(request):
    return HttpResponse(FAVICON_SVG, content_type='image/svg+xml')


def api_root(request):
    return JsonResponse(
        {
            'service': 'Website Traker API',
            'status': 'running',
            'frontend_url': 'http://localhost:5173/website-traker',
            'endpoints': [
                '/api/website-traker/websites/',
                '/api/website-traker/dashboard/summary/',
                '/api/website-traker/leads/',
                '/api/website-traker/reports/',
                '/api/website-traker/activity/',
            ],
        }
    )


urlpatterns = [
    path('', api_root),
    path('favicon.ico', favicon_view, name='favicon'),
    path('tracker.js', tracker_js_view, name='tracker-js'),
    path('website-tracker.js', website_tracker_js_view, name='website-tracker-js-root'),
    path('static/tracker/website-tracker.js', website_tracker_js_view, name='website-tracker-js'),
    path('test-visitor/', test_visitor_view, name='test-visitor'),
    path('admin/', admin.site.urls),
    path('api/website-traker/', include('tracker.urls')),
    path('api/tracking/', include('analytics.urls_tracking')),
    path('api/analytics/', include('analytics.urls')),
]
