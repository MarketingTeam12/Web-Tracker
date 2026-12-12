from datetime import timedelta
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from rest_framework.test import APIClient
from config.asgi import application
from .models import (
    AnalyticsDaily,
    ChatMessage,
    EmailDeliveryLog,
    Lead,
    LeadEvent,
    LiveVisitorState,
    SalesNotification,
    TrackingConfiguration,
    VisitorEvent,
    VisitorSession,
    Website,
)


class WebsiteTrakerAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        call_command('seed_websites')

        dev_group = Group.objects.get(name='Developer')
        viewer_group = Group.objects.get(name='Viewer')

        self.dev_user = User.objects.create_user(username='dev_user', password='password123')
        self.dev_user.groups.add(dev_group)

        self.viewer_user = User.objects.create_user(username='viewer_user', password='password123')
        self.viewer_user.groups.add(viewer_group)

    def test_35_unique_websites_seeded_and_hanioo_in_english(self):
        self.assertEqual(Website.objects.count(), 35)
        hanioo_in = Website.objects.get(domain='hanioo.in')
        self.assertEqual(hanioo_in.language, 'English')

    def test_website_crud_as_developer(self):
        self.client.force_authenticate(user=self.dev_user)
        res = self.client.post(
            '/api/website-traker/websites/',
            {
                'name': 'Test Site',
                'domain': 'testsite.example.com',
                'url': 'https://testsite.example.com',
                'language': 'English',
            },
            format='json',
        )
        self.assertEqual(res.status_code, 201)
        site_id = res.data['id']

        res_get = self.client.get(f'/api/website-traker/websites/{site_id}/')
        self.assertEqual(res_get.status_code, 200)
        self.assertEqual(res_get.data['domain'], 'testsite.example.com')

        res_del = self.client.delete(f'/api/website-traker/websites/{site_id}/')
        self.assertEqual(res_del.status_code, 204)

    def test_viewer_cannot_create_or_delete_website(self):
        self.client.force_authenticate(user=self.viewer_user)
        res = self.client.post(
            '/api/website-traker/websites/',
            {
                'name': 'Blocked Site',
                'domain': 'blocked.example.com',
                'url': 'https://blocked.example.com',
                'language': 'English',
            },
            format='json',
        )
        self.assertEqual(res.status_code, 403)

    def test_lead_event_distinguishes_confirmed_vs_intent(self):
        site = Website.objects.first()
        confirmed = LeadEvent.objects.create(website=site, event_type='Request a Quote')
        intent = LeadEvent.objects.create(website=site, event_type='Phone Click')
        self.assertTrue(confirmed.is_confirmed_lead)
        self.assertFalse(intent.is_confirmed_lead)

    def test_dashboard_summary_and_reports_endpoints(self):
        res_summary = self.client.get('/api/website-traker/dashboard/summary/')
        self.assertEqual(res_summary.status_code, 200)
        self.assertEqual(res_summary.data['total_websites'], 35)

        res_reports = self.client.get('/api/website-traker/reports/')
        self.assertEqual(res_reports.status_code, 200)
        self.assertEqual(len(res_reports.data), 35)

    def test_tracker_js_served(self):
        res = self.client.get('/tracker.js')
        self.assertEqual(res.status_code, 200)
        self.assertIn('application/javascript', res['Content-Type'])

    def test_collect_form_submit_deduplicates_and_intent_click_is_not_lead(self):
        site = Website.objects.get(domain='hanioo.in')
        config = TrackingConfiguration.objects.get(website=site)
        pub_id = str(config.public_tracking_id)

        # Phone click should NOT create a Lead
        res_click = self.client.post(
            '/api/website-traker/collect/',
            {
                'website_id': pub_id,
                'session_id': 'sess-1',
                'event_id': 'evt-click-1',
                'event_type': 'phone_click',
                'page_url': '/contact',
            },
            format='json',
        )
        self.assertEqual(res_click.status_code, 201)
        self.assertEqual(Lead.objects.count(), 0)

        # Confirmed form submission creates 1 Lead
        payload = {
            'website_id': pub_id,
            'session_id': 'sess-1',
            'event_id': 'evt-form-1',
            'event_type': 'form_submit',
            'form_type': 'Request a Quote',
            'name': 'Test Buyer',
            'email': 'buyer@example.com',
            'page_url': '/quote',
        }
        res_form1 = self.client.post('/api/website-traker/collect/', payload, format='json')
        self.assertEqual(res_form1.status_code, 201)
        self.assertEqual(Lead.objects.count(), 1)

        # Duplicate event_id must not create a second Lead
        res_form2 = self.client.post('/api/website-traker/collect/', payload, format='json')
        self.assertEqual(res_form2.status_code, 200)
        self.assertEqual(Lead.objects.count(), 1)
        self.assertLessEqual(EmailDeliveryLog.objects.count(), 1)

    def test_per_user_notification_read_status(self):
        site = Website.objects.first()
        notif = SalesNotification.objects.create(
            website=site,
            event_type='form_submit',
            title='New Lead',
            message='Test notification',
        )

        # dev_user marks read
        self.client.force_authenticate(user=self.dev_user)
        self.client.post(f'/api/website-traker/notifications/{notif.id}/read/')
        res_dev = self.client.get('/api/website-traker/notifications/')
        self.assertTrue(res_dev.data[0]['is_read'])

        # viewer_user still sees it unread
        self.client.force_authenticate(user=self.viewer_user)
        res_viewer = self.client.get('/api/website-traker/notifications/')
        self.assertFalse(res_viewer.data[0]['is_read'])

    def test_public_chat_and_agent_reply_flow(self):
        site = Website.objects.get(domain='hanioo.in')
        config = TrackingConfiguration.objects.get(website=site)
        pub_id = str(config.public_tracking_id)

        res_start = self.client.post(
            '/api/website-traker/chat/public/start/',
            {
                'website_id': pub_id,
                'session_id': 'chat-sess-1',
                'visitor_token': 'vt-1',
                'message': 'Hello, I need pricing',
            },
            format='json',
        )
        self.assertEqual(res_start.status_code, 201)
        conv_id = res_start.data['conversation_id']

        self.client.force_authenticate(user=self.dev_user)
        res_reply = self.client.post(
            f'/api/website-traker/chat/conversations/{conv_id}/reply/',
            {'message': 'Sure! How can we help?'},
            format='json',
        )
        self.assertEqual(res_reply.status_code, 201)
        self.assertEqual(ChatMessage.objects.filter(conversation__conversation_id=conv_id).count(), 2)

    def test_pageview_persists_to_postgres_and_dashboard_summary(self):
        site = Website.objects.get(domain='hanioo.in')
        config = TrackingConfiguration.objects.get(website=site)
        pub_id = str(config.public_tracking_id)

        payload = {
            'website_id': pub_id,
            'session_id': 'pv-sess-1',
            'visitor_token': 'pv-vis-1',
            'event_id': 'pv-evt-1',
            'event_type': 'page_view',
            'page_url': '/translation-services',
            'page_title': 'Translation Services',
            'device_type': 'Desktop',
            'browser': 'Chrome',
        }
        res1 = self.client.post('/api/website-traker/collect/', payload, format='json')
        self.assertEqual(res1.status_code, 201)
        # Duplicate event_id must be ignored
        res2 = self.client.post('/api/website-traker/collect/', payload, format='json')
        self.assertEqual(res2.status_code, 200)
        self.assertEqual(res2.data['status'], 'duplicate_ignored')

        self.assertEqual(VisitorEvent.objects.filter(website=site, event_type='page_view').count(), 1)
        daily = AnalyticsDaily.objects.get(website=site, date=timezone.localdate())
        self.assertEqual(daily.page_views, 1)
        self.assertEqual(daily.visitors, 1)

        summary = self.client.get('/api/website-traker/dashboard/summary/?date_range=today')
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.data['page_views'], 1)
        self.assertEqual(summary.data['total_visitors'], 1)
        self.assertGreaterEqual(summary.data['live_users'], 1)

        live_res = self.client.get('/api/website-traker/live-visitors/')
        self.assertEqual(live_res.status_code, 200)
        self.assertTrue(any(v['session_id'] == 'pv-sess-1' for v in live_res.data))

        # Expire heartbeat > 60s and confirm visitor moves Offline
        LiveVisitorState.objects.filter(session__session_id='pv-sess-1').update(
            last_heartbeat=timezone.now() - timedelta(seconds=65)
        )
        live_after = self.client.get('/api/website-traker/live-visitors/')
        self.assertEqual(live_after.status_code, 200)
        self.assertFalse(any(v['session_id'] == 'pv-sess-1' for v in live_after.data))

    def test_tracking_api_pageview_and_heartbeat_persists_to_postgres(self):
        site = Website.objects.get(domain='hanioo.in')
        res = self.client.post(
            '/api/tracking/pageview/',
            {
                'website_id': 'hanioo-in',
                'visitor_id': 'trk-vis-1',
                'session_id': 'trk-sess-1',
                'event_id': 'trk-evt-1',
                'page_url': '/about',
                'page_title': 'About Hanioo',
                'device_type': 'Mobile',
                'browser': 'Safari',
                'is_new_session': True,
            },
            format='json',
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(VisitorEvent.objects.filter(website=site, event_type='page_view', page_url='/about').count(), 1)
        self.assertTrue(VisitorSession.objects.filter(session_id='trk-sess-1').exists())

        hb = self.client.post(
            '/api/tracking/heartbeat/',
            {
                'website_id': 'hanioo-in',
                'visitor_id': 'trk-vis-1',
                'session_id': 'trk-sess-1',
                'page_url': '/about',
                'visibility': 'visible',
            },
            format='json',
        )
        self.assertEqual(hb.status_code, 200)
        lv = self.client.get('/api/tracking/live-visitors/')
        self.assertEqual(lv.status_code, 200)
        self.assertTrue(any(v['session_id'] == 'trk-sess-1' for v in lv.data['visitors']))


class WebSocketTests(TransactionTestCase):
    async def test_unauthenticated_websocket_rejected_when_debug_false(self):
        communicator = WebsocketCommunicator(application, '/ws/website-traker/notifications/')
        connected, _ = await communicator.connect()
        self.assertFalse(connected)

    @override_settings(DEBUG=True)
    async def test_notifications_websocket_connect_ping_and_broadcast(self):
        communicator = WebsocketCommunicator(application, '/ws/website-traker/notifications/')
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        ack = await communicator.receive_json_from()
        self.assertEqual(ack['type'], 'connection.established')
        self.assertEqual(ack['group'], 'sales_team_notifications')

        await communicator.send_json_to({'type': 'ping'})
        pong = await communicator.receive_json_from()
        self.assertEqual(pong['type'], 'pong')

        layer = get_channel_layer()
        await layer.group_send(
            'sales_team_notifications',
            {
                'type': 'sales_notification',
                'payload': {
                    'type': 'sales.notification',
                    'id': 999,
                    'website_id': 20,
                    'website_name': 'Hanioo (IN)',
                    'domain': 'hanioo.in',
                    'event_type': 'form_submit',
                    'title': 'New Lead',
                    'message': 'Test lead notification',
                    'page_url': '/contact',
                    'session_id': 'sess-ws-1',
                    'visitor_source': 'direct',
                    'created_at': '2026-12-09T12:00:00Z',
                },
            },
        )
        msg = await communicator.receive_json_from()
        self.assertEqual(msg['type'], 'sales.notification')
        self.assertEqual(msg['domain'], 'hanioo.in')
        await communicator.disconnect()

    @override_settings(DEBUG=True)
    async def test_live_visitors_websocket_connect_ping_and_broadcast(self):
        communicator = WebsocketCommunicator(application, '/ws/website-traker/live-visitors/')
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        ack = await communicator.receive_json_from()
        self.assertEqual(ack['type'], 'connection.established')
        self.assertEqual(ack['group'], 'live_visitors')

        await communicator.send_json_to({'type': 'ping'})
        pong = await communicator.receive_json_from()
        self.assertEqual(pong['type'], 'pong')

        layer = get_channel_layer()
        await layer.group_send(
            'live_visitors',
            {
                'type': 'visitor_update',
                'payload': {
                    'type': 'tracking.live_visitor',
                    'visitor': {
                        'website_id': 'hanioo-in',
                        'website_name': 'Hanioo India',
                        'domain': 'hanioo.in',
                        'session_id': 'sess-live-ws-1',
                        'current_page': '/services',
                        'status': 'Online',
                    },
                },
            },
        )
        msg = await communicator.receive_json_from()
        self.assertEqual(msg['type'], 'tracking.live_visitor')
        self.assertEqual(msg['visitor']['session_id'], 'sess-live-ws-1')
        await communicator.disconnect()
