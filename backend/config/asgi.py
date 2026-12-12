"""
ASGI Entrypoint (config/asgi.py)
---------------------------------
Used by Daphne to serve BOTH:
1. Standard HTTP requests (Django views / REST APIs)
2. Real-time WebSocket connections (tracker/routing.py -> tracker/consumers.py)
"""

import os
from channels.auth import AuthMiddlewareStack
from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

django_asgi_app = get_asgi_application()

import tracker.routing  # noqa: E402

application = ProtocolTypeRouter({
    'http': django_asgi_app,
    'websocket': AuthMiddlewareStack(
        URLRouter(tracker.routing.websocket_urlpatterns)
    ),
})
