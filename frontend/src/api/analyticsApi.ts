import axios from 'axios';
import { getApiBaseUrl } from './wsUrl';

export const analyticsApi = axios.create({
  baseURL: `${getApiBaseUrl()}/api/analytics`,
  timeout: 25000,
  headers: { 'Content-Type': 'application/json' },
});

export type AnalyticsDatePreset = 'today' | 'yesterday' | '7d' | '30d' | '90d' | 'month' | 'custom';

export interface GA4PropertyOption {
  account_name: string;
  account_id: string;
  property_name: string;
  property_id: string;
  display_name: string;
}

export interface GA4RealtimeData {
  property_id: string;
  active_users: number;
  screen_page_views: number;
  event_count: number;
  top_pages: Array<{ page: string; active_users: number }>;
}

export interface GTMContainerOption {
  account_id: string;
  account_name: string;
  container_id: string;
  internal_container_id: string;
  container_name: string;
  usage_context: string;
}

export interface GSCPropertyOption {
  site_url: string;
  permission_level: string;
}

export interface MonitoringProviderStats {
  connected: number;
  failed: number;
  not_configured: number;
  never_synced: number;
  last_successful_sync: string | null;
  recent_error: string;
  recent_error_domain: string;
}

export interface ClaritySummaryMetrics {
  sessions: number | null;
  distinct_users: number | null;
  pages_per_session: number | null;
  scroll_depth: number | null;
  engagement_time: number | null;
  dead_clicks: number | null;
  rage_clicks: number | null;
}

export interface MonitoringWebsiteRow {
  website_id: number;
  website_name: string;
  domain: string;
  enabled: boolean;
  tracking_enabled: boolean;
  ga4_configured: boolean;
  gtm_configured: boolean;
  gsc_configured: boolean;
  clarity_configured: boolean;
  ga4: ProviderConnectionState;
  gtm: ProviderConnectionState;
  gsc: ProviderConnectionState;
  clarity: ProviderConnectionState;
  clarity_metrics?: ClaritySummaryMetrics | null;
  clarity_quota?: { used?: number; limit?: number } | null;
  last_successful_sync: string | null;
  last_result: { provider: string; status: string; at: string | null } | null;
}

export interface MonitoringResponse {
  summary: {
    total_websites: number;
    ga4_connected: number;
    gtm_connected: number;
    gsc_connected: number;
    clarity_configured: number;
    successful_syncs: number;
    recent_failures: number;
  };
  providers: Record<'ga4' | 'gtm' | 'gsc' | 'clarity', MonitoringProviderStats>;
  scheduler: {
    registered: boolean;
    registered_count: number;
    tasks: Array<{ name: string; registered: boolean }>;
    cadence: Record<'ga4' | 'gtm' | 'gsc' | 'clarity', string>;
    last_scheduler_sync: {
      provider: string;
      status: string;
      domain: string;
      synced_at: string;
    } | null;
  };
  websites: MonitoringWebsiteRow[];
}

export interface SyncHistoryItem {
  id: number;
  website_id: number;
  domain: string;
  provider: string;
  date_range_key: string;
  status: string;
  connected: boolean;
  error_message: string;
  triggered_by: string;
  synced_at: string;
}

export interface SyncHistoryResponse {
  page: number;
  page_size: number;
  total: number;
  history: SyncHistoryItem[];
}

export interface HeatmapLinksData {
  configured: boolean;
  project_id: string;
  note: string;
  links: {
    dashboard?: string;
    click_heatmap?: string;
    scroll_heatmap?: string;
    area_heatmap?: string;
    recordings?: string;
  };
}

export interface AnalyticsWebsiteRow {
  website_id: number;
  website_name: string;
  domain: string;
  enabled: boolean;
  ga4_property_id: string;
  ga4_measurement_id: string;
  gtm_account_id: string;
  gtm_container_id: string;
  clarity_project_id: string;
  gsc_site_url?: string;
  ga4_status: string;
  gtm_status: string;
  clarity_status: string;
  visitors: number | null;
  active_users: number | null;
  sessions: number | null;
  organic_traffic: number | null;
  last_synced: string | null;
  errors: string[];
  heatmaps: HeatmapLinksData;
}

export interface AnalyticsOverviewData {
  google_account: string;
  total_websites: number;
  ga4_connected: number;
  gtm_connected: number;
  clarity_connected: number;
  websites_with_errors: number;
  last_successful_fetch: string | null;
}

export interface ServiceResult<T = Record<string, unknown>> {
  configured: boolean;
  connected: boolean;
  status: string;
  error: string;
  last_fetched: string;
  reporting_period: string;
  data: T | null;
}

export interface AnalyticsWebsiteDetailData {
  website: AnalyticsWebsiteRow;
  ga4: ServiceResult<Record<string, unknown>>;
  gtm: ServiceResult<Record<string, unknown>>;
  clarity: ServiceResult<Record<string, unknown>>;
  gsc?: ServiceResult<Record<string, unknown>>;
  heatmaps: HeatmapLinksData;
}

export interface ProviderConnectionState {
  status: string;
  connected: boolean;
  last_synced: string | null;
  error: string;
}

export interface WebsiteConnectionRow {
  website_id: number;
  website_name: string;
  domain: string;
  slug: string;
  enabled: boolean;
  ga4_property_id: string;
  ga4_measurement_id: string;
  gtm_account_id: string;
  gtm_container_id: string;
  gsc_site_url: string;
  clarity_project_id: string;
  clarity_token_configured: boolean;
  ga4: ProviderConnectionState;
  gtm: ProviderConnectionState;
  gsc: ProviderConnectionState;
  clarity: ProviderConnectionState;
  last_synced: string | null;
}

export interface ConnectionsMatrixResponse {
  google_oauth: {
    oauth_client_configured: boolean;
    connected: boolean;
    auth_mode: string;
    account_email: string;
    scopes: string[];
    error: string;
  };
  total_websites: number;
  summary: {
    ga4_connected: number;
    gtm_connected: number;
    gsc_connected: number;
    clarity_connected: number;
    with_errors: number;
  };
  websites: WebsiteConnectionRow[];
}

export interface AnalyticsDashboardWebsiteRow {
  website_id: number;
  website_name: string;
  domain: string;
  ga4_status: string;
  ga4_is_stale: boolean;
  ga4_last_synced: string | null;
  ga4_error: string;
  ga4: {
    total_users: number | null;
    active_users: number | null;
    sessions: number | null;
    page_views: number | null;
    organic_traffic: number | null;
  } | null;
  gsc_status: string;
  gsc_is_stale: boolean;
  gsc_last_synced: string | null;
  gsc_error: string;
  gsc: {
    clicks: number | null;
    impressions: number | null;
    ctr: number | null;
    avg_position: number | null;
  } | null;
  gtm_status: string;
  gtm_is_stale: boolean;
  gtm_error: string;
  gtm: {
    container_id: string | null;
    container_status: string | null;
    tags_count: number | null;
    triggers_count: number | null;
  } | null;
  clarity_status: string;
  clarity_is_stale: boolean;
  clarity_error: string;
  clarity: {
    project_id: string | null;
    dead_clicks_count: number;
    rage_clicks_count: number;
    scroll_depth: unknown[];
  } | null;
}

export interface AnalyticsDashboardAggregateResponse {
  google_account: string;
  date_range: {
    preset: string;
    start_date: string;
    end_date: string;
    label: string;
  };
  total_websites: number;
  last_successful_sync: string | null;
  ga4: {
    included_websites: number;
    stale_websites: number;
    last_successful_sync: string | null;
    total_users: number | null;
    active_users: number | null;
    sessions: number | null;
    page_views: number | null;
    organic_traffic: number | null;
    daily_trend: Array<{ date: string; users: number; page_views: number }>;
  };
  gsc: {
    included_websites: number;
    stale_websites: number;
    last_successful_sync: string | null;
    clicks: number | null;
    impressions: number | null;
    ctr: number | null;
    avg_position: number | null;
    daily_trend: Array<{ date: string; clicks: number; impressions: number }>;
  };
  gtm: {
    connected_websites: number;
    published_containers: number;
    error_websites: number;
  };
  clarity: {
    connected_websites: number;
    error_websites: number;
  };
  websites: AnalyticsDashboardWebsiteRow[];
}
