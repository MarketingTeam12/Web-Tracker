import json
import os
from channels.generic.websocket import AsyncWebsocketConsumer


def _require_ws_auth() -> bool:
    return os.getenv('REQUIRE_WS_AUTH', 'false').lower() == 'true'


class SalesNotificationConsumer(AsyncWebsocketConsumer):
    group_name = 'sales_team_notifications'

    async def connect(self):
        user = self.scope.get('user')
        if _require_ws_auth() and (not user or not user.is_authenticated):
            await self.close(code=4401)
            return

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send(
            text_data=json.dumps({
                'type': 'connection.established',
                'group': self.group_name,
            })
        )

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            payload = json.loads(text_data)
        except json.JSONDecodeError:
            return
        if payload.get('type') == 'ping':
            await self.send(text_data=json.dumps({'type': 'pong'}))

    async def sales_notification(self, event):
        await self.send(text_data=json.dumps(event['payload']))


class LiveVisitorConsumer(AsyncWebsocketConsumer):
    group_name = 'live_visitors'

    async def connect(self):
        user = self.scope.get('user')
        if _require_ws_auth() and (not user or not user.is_authenticated):
            await self.close(code=4401)
            return

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send(
            text_data=json.dumps({
                'type': 'connection.established',
                'group': self.group_name,
            })
        )

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            payload = json.loads(text_data)
        except json.JSONDecodeError:
            return
        if payload.get('type') == 'ping':
            await self.send(text_data=json.dumps({'type': 'pong'}))

    async def visitor_update(self, event):
        await self.send(text_data=json.dumps(event['payload']))


class CustomerChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.conversation_id = self.scope['url_route']['kwargs']['conversation_id']
        self.group_name = f'chat_{self.conversation_id}'
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            payload = json.loads(text_data)
        except json.JSONDecodeError:
            return
        if payload.get('type') == 'typing':
            await self.channel_layer.group_send(
                self.group_name,
                {
                    'type': 'chat_event',
                    'payload': {
                        'type': 'typing',
                        'sender_type': payload.get('sender_type', 'visitor'),
                        'is_typing': bool(payload.get('is_typing', False)),
                    },
                },
            )

    async def chat_event(self, event):
        await self.send(text_data=json.dumps(event['payload']))
