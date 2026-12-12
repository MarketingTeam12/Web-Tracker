from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r'^ws/website-traker/notifications/$', consumers.SalesNotificationConsumer.as_asgi()),
    re_path(r'^ws/website-traker/live-visitors/$', consumers.LiveVisitorConsumer.as_asgi()),
    re_path(r'^ws/website-traker/chat/(?P<conversation_id>[^/]+)/$', consumers.CustomerChatConsumer.as_asgi()),
]
