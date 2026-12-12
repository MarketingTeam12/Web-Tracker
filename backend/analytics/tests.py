from django.test import TestCase
from rest_framework.test import APIClient
from .services.heatmap_service import get_clarity_heatmap_links
from .services.website_config_service import get_all_websites


class AnalyticsIntegrationTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_37_websites_config_loaded_without_secrets(self):
        sites = get_all_websites()
        self.assertEqual(len(sites), 37)

        res = self.client.get('/api/analytics/websites/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['total_websites'], 37)
        # Ensure no secret env var values are leaked
        raw_text = str(res.data)
        self.assertNotIn('GOOGLE_CLIENT_SECRET', raw_text)
        self.assertNotIn('GOOGLE_REFRESH_TOKEN', raw_text)

    def test_overview_endpoint_returns_37_sites(self):
        res = self.client.get('/api/analytics/overview/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['total_websites'], 37)
        self.assertEqual(res.data['google_account'], 'honeytranslationmarketing@gmail.com')

    def test_individual_website_detail_and_missing_config_error(self):
        res = self.client.get('/api/analytics/website/1/')
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.data['ga4']['connected'])
        self.assertFalse(res.data['gtm']['connected'])
        self.assertFalse(res.data['clarity']['connected'])
        self.assertIn('not configured', res.data['ga4']['error'].lower())

    def test_heatmap_links_generation(self):
        links = get_clarity_heatmap_links({'clarity_project_id': 'demo123'})
        self.assertTrue(links['configured'])
        self.assertIn('clarity.microsoft.com/projects/view/demo123/heatmaps?heatmapType=Click', links['links']['click_heatmap'])
        self.assertIn('clarity.microsoft.com/projects/view/demo123/recordings', links['links']['recordings'])

    def test_gsc_endpoint_for_hanioo_in(self):
        res = self.client.get('/api/analytics/website/20/gsc/')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['configured'])
        self.assertEqual(res.data['data']['site_url'], 'https://hanioo.in/')
        self.assertIn('search.google.com/search-console', res.data['data']['gsc_url'])

    def test_website_tracker_js_and_live_tracking_flow(self):
        res_js = self.client.get('/website-tracker.js')
        self.assertEqual(res_js.status_code, 200)
        self.assertIn('application/javascript', res_js['Content-Type'])

        # 1. Pageview
        res_pv = self.client.post(
            '/api/tracking/pageview/',
            {
                'website_id': 'hanioo-in',
                'visitor_id': 'vis-100',
                'session_id': 'sess-100',
                'event_id': 'ev-pv-1',
                'page_url': '/services',
                'page_title': 'Services',
                'device_type': 'Desktop',
                'browser': 'Chrome',
                'is_new_session': True,
            },
            format='json',
        )
        self.assertEqual(res_pv.status_code, 201)

        # 2. Live visitor appears on BOTH /api/tracking/live-visitors/ and /api/website-traker/live-visitors/
        res_lv = self.client.get('/api/tracking/live-visitors/?website=hanioo-in')
        self.assertEqual(res_lv.status_code, 200)
        self.assertGreaterEqual(res_lv.data['online_count'], 1)

        res_lv_unified = self.client.get('/api/website-traker/live-visitors/')
        self.assertEqual(res_lv_unified.status_code, 200)
        self.assertTrue(any(v['session_id'] == 'sess-100' for v in res_lv_unified.data))

        # 3. Heartbeat updates page
        res_hb = self.client.post(
            '/api/tracking/heartbeat/',
            {
                'website_id': 'hanioo-in',
                'visitor_id': 'vis-100',
                'session_id': 'sess-100',
                'page_url': '/contact',
                'visibility': 'visible',
            },
            format='json',
        )
        self.assertEqual(res_hb.status_code, 200)
        self.assertEqual(res_hb.data['live_state']['current_page'], '/contact')

        # 3. Button click
        res_btn = self.client.post(
            '/api/tracking/button-click/',
            {
                'website_id': 'hanioo-in',
                'visitor_id': 'vis-100',
                'session_id': 'sess-100',
                'event_id': 'ev-btn-1',
                'button_id': 'contact-us',
                'button_name': 'Contact Us',
                'page_url': '/services',
            },
            format='json',
        )
        self.assertEqual(res_btn.status_code, 201)

        res_btns = self.client.get('/api/tracking/website/hanioo-in/buttons/')
        self.assertEqual(res_btns.status_code, 200)
        self.assertEqual(res_btns.data['buttons'][0]['button_name'], 'Contact Us')
        self.assertEqual(res_btns.data['buttons'][0]['total_clicks'], 1)

        # 4. Form submit
        res_form = self.client.post(
            '/api/tracking/form-submit/',
            {
                'website_id': 'hanioo-in',
                'visitor_id': 'vis-100',
                'session_id': 'sess-100',
                'event_id': 'ev-form-1',
                'form_id': 'quote-form',
                'form_name': 'Get Quote',
                'page_url': '/services',
                'submission_status': 'success',
            },
            format='json',
        )
        self.assertEqual(res_form.status_code, 201)

        # 5. Session end removes visitor from online list
        res_end = self.client.post(
            '/api/tracking/session-end/',
            {
                'website_id': 'hanioo-in',
                'visitor_id': 'vis-100',
                'session_id': 'sess-100',
                'page_url': '/services',
            },
            format='json',
        )
        self.assertEqual(res_end.status_code, 200)
        res_lv_after = self.client.get('/api/tracking/live-visitors/?website=hanioo-in')
        self.assertFalse(any(v['session_id'] == 'sess-100' for v in res_lv_after.data['visitors']))


class GTMContainerDiscoveryTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = APIClient(HTTP_HOST='127.0.0.1')

    def test_empty_mappings_fast_response(self):
        res = self.client.get('/api/analytics/gtm/containers/')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['connected'])
        self.assertEqual(res.data['source'], 'database')
        self.assertEqual(res.data['count'], 0)
        self.assertEqual(res.data['containers'], [])

    def test_existing_mapped_containers_fast_response(self):
        from tracker.models import TrackingConfiguration, Website
        w = Website.objects.create(name='Test Site', url='https://example.com', domain='example.com')
        TrackingConfiguration.objects.create(
            website=w,
            gtm_account_id='1001',
            gtm_container_id='GTM-TEST123',
        )
        res = self.client.get('/api/analytics/gtm/containers/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['source'], 'database')
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['containers'][0]['container_id'], 'GTM-TEST123')
        self.assertEqual(res.data['containers'][0]['source'], 'mapped')

    def test_discovery_success_pagination_and_cache(self):
        from unittest.mock import MagicMock, patch
        from django.core.cache import cache
        from analytics.services.gtm_service import GTM_DISCOVERY_CACHE_KEY

        mock_service = MagicMock()
        mock_service.accounts().list.return_value.execute.side_effect = [
            {'account': [{'accountId': '111', 'name': 'Acc 1', 'path': 'accounts/111'}], 'nextPageToken': 'p2'},
            {'account': [{'accountId': '222', 'name': 'Acc 2', 'path': 'accounts/222'}]},
        ]
        mock_service.accounts().containers().list.return_value.execute.side_effect = [
            {'container': [{'publicId': 'GTM-AAA', 'containerId': '1', 'name': 'Site A', 'usageContext': ['web']}]},
            {'container': [{'publicId': 'GTM-BBB', 'containerId': '2', 'name': 'Site B', 'usageContext': ['web']}]},
        ]

        with patch('analytics.services.gtm_service.get_google_credentials', return_value=(MagicMock(), None)), \
             patch('analytics.services.gtm_service.build', return_value=mock_service):
            res = self.client.get('/api/analytics/gtm/containers/?discover=1')
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.data['count'], 2)
            self.assertFalse(res.data['partial'])
            self.assertFalse(res.data['cached'])

            # Second call should hit cache without calling Google API again
            res_cached = self.client.get('/api/analytics/gtm/containers/?discover=1')
            self.assertEqual(res_cached.status_code, 200)
            self.assertTrue(res_cached.data['cached'])
            self.assertEqual(mock_service.accounts().list.call_count, 2)

            # Expire/clear cache -> should re-query
            cache.delete(GTM_DISCOVERY_CACHE_KEY)
            self.assertIsNone(cache.get(GTM_DISCOVERY_CACHE_KEY))

    def test_discovery_429_rate_limit_and_partial_account_failure(self):
        from unittest.mock import MagicMock, patch
        from googleapiclient.errors import HttpError

        resp_403 = MagicMock(status=403, reason='Forbidden')
        resp_429 = MagicMock(status=429, reason='Too Many Requests')

        mock_service = MagicMock()
        mock_service.accounts().list.return_value.execute.return_value = {
            'account': [
                {'accountId': '111', 'name': 'Acc 1', 'path': 'accounts/111'},
                {'accountId': '222', 'name': 'Acc 2', 'path': 'accounts/222'},
                {'accountId': '333', 'name': 'Acc 3', 'path': 'accounts/333'},
            ]
        }
        mock_service.accounts().containers().list.return_value.execute.side_effect = [
            HttpError(resp_403, b'forbidden'),
            {'container': [{'publicId': 'GTM-OK222', 'containerId': '2', 'name': 'OK 2', 'usageContext': ['web']}]},
            HttpError(resp_429, b'rateLimitExceeded'),
        ]

        with patch('analytics.services.gtm_service.get_google_credentials', return_value=(MagicMock(), None)), \
             patch('analytics.services.gtm_service.build', return_value=mock_service):
            res = self.client.get('/api/analytics/gtm/containers/?discover=1')
            self.assertEqual(res.status_code, 200)
            self.assertTrue(res.data['partial'])
            self.assertIn('429', res.data['error'])
            self.assertEqual(len(res.data['warnings']), 2)
            self.assertTrue(any(c['container_id'] == 'GTM-OK222' for c in res.data['containers']))


class AutomatedSyncTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        from tracker.models import TrackingConfiguration, Website
        cache.clear()
        self.w1 = Website.objects.create(name='Site 1', url='https://site1.example', domain='site1.example')
        self.tc1 = TrackingConfiguration.objects.create(
            website=self.w1,
            ga4_property_id='111111',
            gtm_account_id='222',
            gtm_container_id='GTM-SITE1',
            gsc_site_url='sc-domain:site1.example',
            clarity_project_id='clar1',
        )
        self.w2 = Website.objects.create(name='Site 2', url='https://site2.example', domain='site2.example')
        self.tc2 = TrackingConfiguration.objects.create(
            website=self.w2,
            ga4_property_id='333333',
        )

    def test_lock_duplicate_prevention_and_release_after_exception(self):
        from analytics.services.snapshot_service import acquire_sync_lock

        with acquire_sync_lock('test:lock:1') as acq1:
            self.assertTrue(acq1)
            with acquire_sync_lock('test:lock:1') as acq2:
                self.assertFalse(acq2)

        # Lock should be released after exception
        try:
            with acquire_sync_lock('test:lock:2') as acq3:
                self.assertTrue(acq3)
                raise RuntimeError('boom')
        except RuntimeError:
            pass

        with acquire_sync_lock('test:lock:2') as acq4:
            self.assertTrue(acq4)

    def test_provider_website_stale_and_scheduler_attribution(self):
        from unittest.mock import patch
        from analytics.services.snapshot_service import sync_all_websites_integrations
        from tracker.models import IntegrationSyncHistory

        fake_ga4 = {'configured': True, 'connected': True, 'status': 'Connected', 'error': '', 'data': {'total_users': 10}}
        with patch('analytics.services.ga4_service.fetch_ga4_report', return_value=fake_ga4) as m_ga4, \
             patch('analytics.services.gtm_service.fetch_gtm_details') as m_gtm:
            # Website filtering + provider filtering
            res = sync_all_websites_integrations(
                provider='ga4',
                website_id=self.w1.id,
                triggered_by='scheduler',
                delay_seconds=0,
            )
            self.assertEqual(res['synced_websites'], 1)
            self.assertEqual(m_ga4.call_count, 1)
            self.assertEqual(m_gtm.call_count, 0)

        # Manual save_snapshot attribution vs scheduler attribution
        from analytics.services.snapshot_service import save_snapshot
        save_snapshot(self.w1.id, 'ga4', fake_ga4, '30d', triggered_by='scheduler')
        self.assertEqual(IntegrationSyncHistory.objects.filter(triggered_by='scheduler').count(), 1)

        # Stale detection: fresh snapshot skipped with stale_only=True
        with patch('analytics.services.ga4_service.fetch_ga4_report') as m_ga4_stale:
            res_stale = sync_all_websites_integrations(
                provider='ga4',
                website_id=self.w1.id,
                stale_only=True,
                triggered_by='scheduler',
                delay_seconds=0,
            )
            self.assertEqual(m_ga4_stale.call_count, 0)
            self.assertEqual(res_stale['skipped_websites'], 1)

    def test_multi_website_sync_and_clarity_quota(self):
        from unittest.mock import patch
        from analytics.services.clarity_service import CLARITY_DAILY_LIMIT, fetch_clarity_metrics
        from analytics.services.snapshot_service import sync_all_websites_integrations
        from tracker.models import IntegrationSyncHistory

        fake_ga4 = {'configured': True, 'connected': True, 'status': 'Connected', 'error': '', 'data': {'total_users': 5}}
        with patch('analytics.services.ga4_service.fetch_ga4_report', return_value=fake_ga4) as m_ga4:
            res = sync_all_websites_integrations(provider='ga4', delay_seconds=0, triggered_by='scheduler')
            self.assertEqual(res['synced_websites'], 2)
            self.assertEqual(m_ga4.call_count, 2)

        # Clarity daily quota enforcement (10/day)
        for _ in range(CLARITY_DAILY_LIMIT):
            IntegrationSyncHistory.objects.create(
                website=self.w1, provider='clarity', date_range_key='3d', status='Connected', connected=True
            )
        with patch('analytics.services.clarity_service.get_clarity_api_token', return_value='tok'), \
             patch('analytics.services.clarity_service.requests.get') as m_req:
            out = fetch_clarity_metrics({'website_id': self.w1.id, 'clarity_project_id': 'clar1', 'slug': 'site1'}, force_refresh=True)
            self.assertFalse(out['connected'])
            self.assertIn('quota', out['error'].lower())
            self.assertEqual(m_req.call_count, 0)

    def test_gtm_http_429_retry_handling(self):
        from unittest.mock import MagicMock, patch
        from googleapiclient.errors import HttpError
        from analytics.services.gtm_service import fetch_gtm_details

        resp_429 = MagicMock(status=429, reason='Too Many Requests')
        mock_svc = MagicMock()
        mock_svc.accounts().list.return_value.execute.side_effect = [
            HttpError(resp_429, b'rateLimitExceeded'),
            {'account': [{'accountId': '222', 'name': 'Acc', 'path': 'accounts/222'}]},
        ]
        mock_svc.accounts().containers().list.return_value.execute.return_value = {
            'container': [{'publicId': 'GTM-SITE1', 'containerId': '1', 'name': 'Site1', 'path': 'accounts/222/containers/1'}]
        }
        mock_svc.accounts().containers().workspaces().list.return_value.execute.return_value = {'workspace': []}
        mock_svc.accounts().containers().versions().live.return_value.execute.return_value = {
            'containerVersionId': '1',
            'name': 'v1',
        }
        mock_svc.accounts().containers().version_headers().latest.return_value.execute.return_value = {
            'containerVersionId': '1',
            'name': 'v1',
        }

        with patch('analytics.services.gtm_service.get_google_credentials', return_value=(MagicMock(), None)), \
             patch('analytics.services.gtm_service.build', return_value=mock_svc), \
             patch('analytics.services.snapshot_service.time.sleep'):
            out = fetch_gtm_details({'website_id': self.w1.id, 'gtm_account_id': '222', 'gtm_container_id': 'GTM-SITE1'}, force_refresh=True)
            self.assertTrue(out['connected'])
            self.assertEqual(mock_svc.accounts().list.return_value.execute.call_count, 2)


class MonitoringEndpointTests(TestCase):
    def setUp(self):
        from tracker.models import ExternalAnalyticsSnapshot, IntegrationSyncHistory, TrackingConfiguration, Website
        self.client = APIClient(HTTP_HOST='127.0.0.1')
        self.w_en = Website.objects.create(name='Enabled Site', url='https://en.example', domain='en.example')
        TrackingConfiguration.objects.create(
            website=self.w_en, tracking_enabled=True, ga4_property_id='101', gtm_container_id='GTM-EN1'
        )
        self.w_dis = Website.objects.create(name='Disabled Site', url='https://dis.example', domain='dis.example')
        TrackingConfiguration.objects.create(
            website=self.w_dis, tracking_enabled=False, ga4_property_id='102'
        )
        ExternalAnalyticsSnapshot.objects.create(
            website=self.w_en, provider='ga4', date_range_key='30d', status='Connected', connected=True
        )
        ExternalAnalyticsSnapshot.objects.create(
            website=self.w_dis, provider='ga4', date_range_key='30d', status='Error', connected=False, error_message='403'
        )
        IntegrationSyncHistory.objects.create(
            website=self.w_en, provider='ga4', date_range_key='30d', status='Connected', connected=True, triggered_by='scheduler'
        )
        IntegrationSyncHistory.objects.create(
            website=self.w_dis, provider='ga4', date_range_key='30d', status='Error', connected=False, error_message='403', triggered_by='api'
        )

    def test_monitoring_returns_all_sites_states_and_paginated_history(self):
        res = self.client.get('/api/analytics/monitoring/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['summary']['total_websites'], 2)
        self.assertEqual(res.data['summary']['ga4_connected'], 1)
        self.assertEqual(res.data['providers']['ga4']['failed'], 1)
        self.assertEqual(res.data['providers']['gtm']['never_synced'], 1)
        self.assertEqual(res.data['providers']['clarity']['not_configured'], 2)
        by_dom = {w['domain']: w for w in res.data['websites']}
        self.assertIn('dis.example', by_dom)
        self.assertFalse(by_dom['dis.example']['tracking_enabled'])
        self.assertEqual(by_dom['en.example']['gtm']['status'], 'Never Synced')

        h_res = self.client.get('/api/analytics/sync-history/?page=1&page_size=10&provider=ga4')
        self.assertEqual(h_res.status_code, 200)
        self.assertEqual(h_res.data['total'], 2)
        self.assertEqual(len(h_res.data['history']), 2)


class ClarityPilotTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        from tracker.models import TrackingConfiguration, Website
        cache.clear()
        self.w = Website.objects.create(
            name='Honey Translations',
            url='https://honeytranslations.com',
            domain='honeytranslations.com',
            slug='honeytranslations-com',
        )
        self.tc = TrackingConfiguration.objects.create(
            website=self.w,
            clarity_project_id='z555m7fubl',
        )
        self.site = {
            'website_id': self.w.id,
            'domain': self.w.domain,
            'slug': self.w.slug,
            'clarity_project_id': 'z555m7fubl',
            'clarity_api_token_env': 'CLARITY_API_TOKEN',
        }

    def test_missing_project_id_and_missing_token(self):
        from unittest.mock import patch
        from analytics.services.clarity_service import fetch_clarity_metrics

        res_no_id = fetch_clarity_metrics({**self.site, 'clarity_project_id': ''})
        self.assertFalse(res_no_id['configured'])
        self.assertFalse(res_no_id['connected'])

        with patch('analytics.services.clarity_service.get_clarity_api_token', return_value=None):
            res_no_tok = fetch_clarity_metrics(self.site)
            self.assertTrue(res_no_tok['configured'])
            self.assertFalse(res_no_tok['connected'])

    def test_success_missing_metrics_and_persistence(self):
        from unittest.mock import MagicMock, patch
        from analytics.services.clarity_service import fetch_clarity_metrics
        from tracker.models import ExternalAnalyticsSnapshot, IntegrationSyncHistory

        mock_resp = MagicMock(status_code=200)
        mock_resp.json.return_value = [
            {
                'metricName': 'Traffic',
                'information': [{'totalSessionCount': '42', 'distinctUserCount': '30', 'PagesPerSessionPercentage': 2.5}],
            },
            {
                'metricName': 'ScrollDepth',
                'information': [{'averageScrollDepth': 64.2}],
            },
        ]
        with patch('analytics.services.clarity_service.get_clarity_api_token', return_value='tok'), \
             patch('analytics.services.clarity_service.requests.get', return_value=mock_resp) as m_get:
            res = fetch_clarity_metrics(self.site, preset='today', force_refresh=True)
            self.assertEqual(m_get.call_count, 1)
            self.assertTrue(res['connected'])
            self.assertEqual(res['data']['metric_names'], ['Traffic', 'ScrollDepth'])
            self.assertEqual(res['data']['summary']['sessions'], 42)
            self.assertEqual(res['data']['summary']['distinct_users'], 30)
            self.assertEqual(res['data']['summary']['scroll_depth'], 64.2)
            # Missing metrics must be None (unavailable), not 0
            self.assertIsNone(res['data']['summary']['dead_clicks'])
            self.assertIsNone(res['data']['summary']['rage_clicks'])

        self.assertTrue(ExternalAnalyticsSnapshot.objects.filter(website=self.w, provider='clarity', connected=True).exists())
        self.assertTrue(IntegrationSyncHistory.objects.filter(website=self.w, provider='clarity', connected=True).exists())

    def test_http_401_403_429_and_malformed_responses(self):
        from unittest.mock import MagicMock, patch
        from analytics.services.clarity_service import fetch_clarity_metrics

        for code in (401, 403, 429):
            mock_resp = MagicMock(status_code=code)
            with patch('analytics.services.clarity_service.get_clarity_api_token', return_value='tok'), \
                 patch('analytics.services.clarity_service.requests.get', return_value=mock_resp) as m_get:
                res = fetch_clarity_metrics(self.site, preset='1d', force_refresh=True)
                self.assertFalse(res['connected'])
                self.assertEqual(m_get.call_count, 1)  # never retries 429/401/403

        # Malformed non-list JSON
        bad_list = MagicMock(status_code=200)
        bad_list.json.return_value = {'unexpected': 'dict'}
        with patch('analytics.services.clarity_service.get_clarity_api_token', return_value='tok'), \
             patch('analytics.services.clarity_service.requests.get', return_value=bad_list):
            res_bad = fetch_clarity_metrics(self.site, preset='1d', force_refresh=True)
            self.assertFalse(res_bad['connected'])
            self.assertIn('Malformed', res_bad['error'])

        # Malformed invalid JSON
        bad_json = MagicMock(status_code=200)
        bad_json.json.side_effect = ValueError('bad json')
        with patch('analytics.services.clarity_service.get_clarity_api_token', return_value='tok'), \
             patch('analytics.services.clarity_service.requests.get', return_value=bad_json):
            res_json = fetch_clarity_metrics(self.site, preset='1d', force_refresh=True)
            self.assertFalse(res_json['connected'])
            self.assertIn('Malformed', res_json['error'])

    def test_daily_quota_and_duplicate_lock(self):
        from unittest.mock import patch
        from analytics.services.clarity_service import CLARITY_DAILY_LIMIT, fetch_clarity_metrics
        from analytics.services.snapshot_service import acquire_sync_lock
        from tracker.models import IntegrationSyncHistory

        with acquire_sync_lock(f'clarity:{self.w.id}') as acq:
            self.assertTrue(acq)
            with patch('analytics.services.clarity_service.get_clarity_api_token', return_value='tok'), \
                 patch('analytics.services.clarity_service.requests.get') as m_get:
                res_locked = fetch_clarity_metrics(self.site, preset='1d', force_refresh=True)
                self.assertFalse(res_locked['connected'])
                self.assertIn('already in progress', res_locked['error'])
                self.assertEqual(m_get.call_count, 0)

        for _ in range(CLARITY_DAILY_LIMIT):
            IntegrationSyncHistory.objects.create(
                website=self.w, provider='clarity', date_range_key='1d', status='Connected', connected=True
            )
        with patch('analytics.services.clarity_service.get_clarity_api_token', return_value='tok'), \
             patch('analytics.services.clarity_service.requests.get') as m_get:
            res_quota = fetch_clarity_metrics(self.site, preset='1d', force_refresh=True)
            self.assertFalse(res_quota['connected'])
            self.assertIn('quota', res_quota['error'].lower())
            self.assertEqual(m_get.call_count, 0)


class GA4RealtimeAllTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        from tracker.models import TrackingConfiguration, Website
        cache.clear()
        self.client = APIClient(HTTP_HOST='127.0.0.1')
        self.w1 = Website.objects.create(name='Site A', url='https://a.example', domain='a.example')
        TrackingConfiguration.objects.create(website=self.w1, ga4_property_id='10001')
        self.w2 = Website.objects.create(name='Site B', url='https://b.example', domain='b.example')
        TrackingConfiguration.objects.create(website=self.w2, ga4_property_id='')

    def test_multi_website_realtime_isolation_and_null_for_unconfigured(self):
        from unittest.mock import patch
        def _fake_rt(site, force_refresh=False):
            return {
                'configured': True,
                'connected': True,
                'data': {'property_id': site['ga4_property_id'], 'active_users': 4},
                'error': '',
            }
        with patch('analytics.services.ga4_service.fetch_ga4_realtime', side_effect=_fake_rt):
            res = self.client.get('/api/analytics/ga4/realtime/')
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.data['configured_websites'], 1)
            self.assertEqual(res.data['connected_websites'], 1)
            self.assertEqual(res.data['total_active_users'], 4)
            by_dom = {w['domain']: w for w in res.data['websites']}
            self.assertEqual(by_dom['a.example']['active_users'], 4)
            self.assertIsNone(by_dom['b.example']['active_users'])


class Phase10ConsistencyTests(TestCase):
    def setUp(self):
        from tracker.models import TrackingConfiguration, VisitorEvent, VisitorSession, Website
        self.client = APIClient(HTTP_HOST='127.0.0.1')
        self.w_cc = Website.objects.create(name='Hanioo CC', url='https://hanioo.cc', domain='hanioo.cc')
        TrackingConfiguration.objects.create(website=self.w_cc, tracking_enabled=True, ga4_property_id='530485421')
        self.w_ht = Website.objects.create(name='Honey Translations', url='https://honeytranslations.com', domain='honeytranslations.com')
        TrackingConfiguration.objects.create(website=self.w_ht, tracking_enabled=True, ga4_property_id='476871794')

        s1 = VisitorSession.objects.create(website=self.w_cc, session_id='s-cc-1', visitor_token='v1')
        VisitorEvent.objects.create(event_id='ev-1', website=self.w_cc, session=s1, event_type='button_click', element_label='Contact Us', page_url='/')
        VisitorEvent.objects.create(event_id='ev-2', website=self.w_cc, session=s1, event_type='heatmap_click', element_label='div', page_url='/', metadata={'x_pct': 10, 'y_pct': 20})
        VisitorEvent.objects.create(event_id='ev-3', website=self.w_cc, session=s1, event_type='heatmap_click', element_label='svg', page_url='/', metadata={'x_pct': 30, 'y_pct': 40})

        s2 = VisitorSession.objects.create(website=self.w_ht, session_id='s-ht-1', visitor_token='v2')
        VisitorEvent.objects.create(event_id='ev-4', website=self.w_ht, session=s2, event_type='whatsapp_click', element_label='whatsapp', page_url='/contact')

    def test_button_clicks_and_heatmap_consistency_plus_friendly_labels(self):
        for w in (self.w_cc, self.w_ht):
            for preset in ('today', '30d'):
                r_ana = self.client.get(f'/api/website-traker/websites/{w.id}/analytics/?date_range={preset}')
                r_hm = self.client.get(f'/api/website-traker/websites/{w.id}/heatmap/?date_range={preset}')
                self.assertEqual(r_ana.status_code, 200)
                self.assertEqual(r_hm.status_code, 200)
                self.assertEqual(r_ana.data['total_button_clicks'], r_hm.data['total_clicks'])

        r_hm_cc = self.client.get(f'/api/website-traker/websites/{self.w_cc.id}/heatmap/?date_range=30d')
        labels = [el['label'] for el in r_hm_cc.data['top_elements']]
        self.assertIn('Contact Us', labels)
        self.assertIn('Content Section', labels)
        self.assertIn('Icon', labels)
        self.assertNotIn('div', labels)
        self.assertNotIn('svg', labels)


class HaniooInAndCcLiveVisitorTests(TestCase):
    def setUp(self):
        from tracker.models import TrackingConfiguration, Website
        self.client = APIClient(HTTP_HOST='127.0.0.1')
        self.w_in = Website.objects.create(name='Hanioo India', url='https://hanioo.in', domain='hanioo.in', slug='hanioo-in')
        self.tc_in = TrackingConfiguration.objects.create(
            website=self.w_in,
            tracking_enabled=True,
            visitor_tracking_enabled=True,
        )
        self.w_cc = Website.objects.create(name='Hanioo CC', url='https://hanioo.cc', domain='hanioo.cc', slug='hanioo-cc')
        self.tc_cc = TrackingConfiguration.objects.create(
            website=self.w_cc,
            tracking_enabled=True,
            visitor_tracking_enabled=True,
        )

    def test_four_sessions_per_site_isolation_and_expiry(self):
        # 1. Widget config returns 200 for both hanioo.in and hanioo.cc
        r_cfg_in = self.client.get(f'/api/website-traker/widget/config/?website_id={self.tc_in.public_tracking_id}')
        r_cfg_cc = self.client.get(f'/api/website-traker/widget/config/?website_id={self.tc_cc.public_tracking_id}')
        self.assertEqual(r_cfg_in.status_code, 200)
        self.assertEqual(r_cfg_cc.status_code, 200)

        # 2. Register 4 separate sessions on hanioo.in and 4 on hanioo.cc
        for i in range(4):
            r_in = self.client.post(
                '/api/website-traker/collect/',
                {
                    'website_id': str(self.tc_in.public_tracking_id),
                    'event_id': f'ev-in-{i}',
                    'visitor_token': f'vin-{i}',
                    'session_id': f'sin-{i}',
                    'event_type': 'page_view',
                    'page_url': '/',
                },
                format='json',
                HTTP_ORIGIN='https://hanioo.in',
            )
            self.assertEqual(r_in.status_code, 201)

            r_cc = self.client.post(
                '/api/website-traker/collect/',
                {
                    'website_id': str(self.tc_cc.public_tracking_id),
                    'event_id': f'ev-cc-{i}',
                    'visitor_token': f'vcc-{i}',
                    'session_id': f'scc-{i}',
                    'event_type': 'page_view',
                    'page_url': '/',
                },
                format='json',
                HTTP_ORIGIN='https://hanioo.cc',
            )
            self.assertEqual(r_cc.status_code, 201)

        # Duplicate heartbeat on sin-0 must not create a 5th visitor
        r_hb = self.client.post(
            '/api/website-traker/collect/',
            {
                'website_id': str(self.tc_in.public_tracking_id),
                'event_id': 'ev-in-hb-0',
                'visitor_token': 'vin-0',
                'session_id': 'sin-0',
                'event_type': 'heartbeat',
                'page_url': '/about.php',
            },
            format='json',
            HTTP_ORIGIN='https://hanioo.in',
        )
        self.assertEqual(r_hb.status_code, 200)

        lv_in = self.client.get(f'/api/website-traker/live-visitors/?website_id={self.w_in.id}')
        lv_cc = self.client.get(f'/api/website-traker/live-visitors/?website_id={self.w_cc.id}')
        self.assertEqual(len([x for x in lv_in.data if x.get('status') == 'Active']), 4)
        self.assertEqual(len([x for x in lv_cc.data if x.get('status') == 'Active']), 4)

        summary = self.client.get('/api/website-traker/dashboard/summary/')
        self.assertEqual(summary.data['live_users'], 8)

        # Close 1 hanioo.in session -> count updates to 3 and combined to 7
        self.client.post(
            '/api/website-traker/collect/',
            {
                'website_id': str(self.tc_in.public_tracking_id),
                'event_id': 'ev-in-left-0',
                'visitor_token': 'vin-0',
                'session_id': 'sin-0',
                'event_type': 'visitor_left',
                'page_url': '/about.php',
            },
            format='json',
            HTTP_ORIGIN='https://hanioo.in',
        )
        lv_in_after = self.client.get(f'/api/website-traker/live-visitors/?website_id={self.w_in.id}')
        summary_after = self.client.get('/api/website-traker/dashboard/summary/')
        self.assertEqual(len([x for x in lv_in_after.data if x.get('status') == 'Active']), 3)
        self.assertEqual(summary_after.data['live_users'], 7)
