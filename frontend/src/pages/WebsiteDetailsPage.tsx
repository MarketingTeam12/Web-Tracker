import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  ExternalLink,
  RefreshCw,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { DateFilterBar } from '../components/DateFilterBar';
import { DemoBanner } from '../components/DemoBanner';
import { StatusBadge } from '../components/StatusBadge';
import { ClarityDashboard } from '../components/analytics/ClarityDashboard';
import { GA4Dashboard } from '../components/analytics/GA4Dashboard';
import { GSCDashboard } from '../components/analytics/GSCDashboard';
import { GTMDashboard } from '../components/analytics/GTMDashboard';
import { InAppHeatmap } from '../components/analytics/InAppHeatmap';
import { analyticsApi, type AnalyticsWebsiteDetailData, type SyncHistoryItem } from '../api/analyticsApi';
import { apiClient, trackingApi } from '../api/client';
import { useRealtime } from '../context/RealtimeContext';
import { useTracker } from '../context/TrackerContext';
import type { LeadEventType } from '../types/tracker';

const TABS = [
  'Overview',
  'Visitor Analytics',
  'Search Console',
  'Page Views',
  'Button Clicks',
  'Lead Generation',
  'Heatmaps',
] as const;

type TabName = (typeof TABS)[number];

export function WebsiteDetailsPage() {
  const { id } = useParams();
  const {
    websites,
    leadEvents,
    currentRole,
    checkWebsiteStatus,
    addLeadEvent,
    dateRange,
    customStartDate,
    customEndDate,
  } = useTracker();
  const { liveVisitors } = useRealtime();

  const [leadEventType, setLeadEventType] = useState<LeadEventType>('Request a Quote');
  const [leadLandingPage, setLeadLandingPage] = useState('/contact-us');

  const site = websites.find((w) => w.id === Number(id));
  const siteLiveUsers = site
    ? new Set(
        liveVisitors
          .filter((v) => v.website_id === site.id && v.status === 'Active')
          .map((v) => v.session_id)
      ).size
    : 0;
  const [activeTab, setActiveTab] = useState<TabName>('Overview');
  const [analyticsDetail, setAnalyticsDetail] = useState<AnalyticsWebsiteDetailData | null>(null);
  const [analyticsLoading, setAnalyticsLoading] = useState(false);
  const [syncingGa4, setSyncingGa4] = useState(false);
  const [siteSyncHistory, setSiteSyncHistory] = useState<SyncHistoryItem[]>([]);
  const [topPages, setTopPages] = useState<Array<{ page_url: string; views: number }>>([]);
  const [trackedButtons, setTrackedButtons] = useState<
    Array<{ button_id: string; button_name: string; page_url: string; total_clicks: number; unique_visitors: number }>
  >([]);
  const [clickAnalytics, setClickAnalytics] = useState<{
    total_button_clicks: number;
    intent_clicks: number;
    most_clicked_button: { label: string; clicks: number } | null;
    button_breakdown: Array<{ label: string; clicks: number; unique_visitors: number; page_url: string }>;
    click_trend: Array<{ date: string; clicks: number }>;
    page_click_breakdown: Array<{ page_url: string; clicks: number }>;
  } | null>(null);
  const [trackedPages, setTrackedPages] = useState<
    Array<{ page_url: string; page_views: number; unique_visitors: number; sessions: number; new_visitors: number; returning_visitors: number }>
  >([]);

  useEffect(() => {
    if (!site) return;
    setAnalyticsLoading(true);
    analyticsApi
      .get<AnalyticsWebsiteDetailData>(`/website/${site.id}/`, {
        params: {
          date_range: dateRange,
          ...(dateRange === 'custom' ? { start_date: customStartDate, end_date: customEndDate } : {}),
        },
      })
      .then((res) => setAnalyticsDetail(res.data))
      .catch(() => {})
      .finally(() => setAnalyticsLoading(false));

    analyticsApi
      .get<{ history: SyncHistoryItem[] }>(`/website/${site.id}/sync-history/`)
      .then((res) => setSiteSyncHistory(res.data.history || []))
      .catch(() => {});

    apiClient
      .get<{
        top_pages?: Array<{ page_url: string; views: number; unique_visitors?: number; sessions?: number }>;
        total_button_clicks?: number;
        intent_clicks?: number;
        most_clicked_button?: { label: string; clicks: number } | null;
        button_breakdown?: Array<{ label: string; clicks: number; unique_visitors: number; page_url: string }>;
        click_trend?: Array<{ date: string; clicks: number }>;
        page_click_breakdown?: Array<{ page_url: string; clicks: number }>;
        button_events?: Array<{
          event_type: string;
          element_label: string;
          page_url: string;
          created_at: string;
        }>;
      }>(`/websites/${site.id}/analytics/`, {
        params: {
          date_range: dateRange,
          ...(dateRange === 'custom' ? { start_date: customStartDate, end_date: customEndDate } : {}),
        },
      })
      .then((res) => {
        setTopPages(res.data.top_pages || []);
        setClickAnalytics({
          total_button_clicks: res.data.total_button_clicks ?? 0,
          intent_clicks: res.data.intent_clicks ?? 0,
          most_clicked_button: res.data.most_clicked_button ?? null,
          button_breakdown: res.data.button_breakdown || [],
          click_trend: res.data.click_trend || [],
          page_click_breakdown: res.data.page_click_breakdown || [],
        });
      })
      .catch(() => {});

    trackingApi
      .get<{ buttons: typeof trackedButtons }>(`/website/${site.domain}/buttons/`)
      .then((res) => setTrackedButtons(res.data.buttons || []))
      .catch(() => {});

    trackingApi
      .get<{ pages: typeof trackedPages }>(`/website/${site.domain}/pages/`)
      .then((res) => setTrackedPages(res.data.pages || []))
      .catch(() => {});
  }, [site?.id, dateRange, customStartDate, customEndDate]);

  if (!site) {
    return (
      <div className="rounded-2xl border border-slate-200 p-8 text-center">
        <p className="text-base font-semibold text-[#212121]">Website not found</p>
        <Link
          to="/website-traker/websites"
          className="mt-3 inline-flex items-center gap-1.5 text-sm font-medium text-[#2563eb] hover:underline"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Websites
        </Link>
      </div>
    );
  }

  const isDeveloper = currentRole === 'Developer';
  const siteLeads = leadEvents.filter((l) => l.website_id === site.id);
  const conversionRate =
    site.visitors > 0 ? ((site.leads / site.visitors) * 100).toFixed(2) : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <Link
            to="/website-traker/websites"
            className="mb-2 inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-[#2563eb]"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Websites
          </Link>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-bold text-[#212121]">{site.name}</h1>
            <StatusBadge status={site.status} />
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">
              {site.language}
            </span>
          </div>
          <a
            href={site.url}
            target="_blank"
            rel="noreferrer"
            className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-[#2563eb] hover:underline"
          >
            {site.url} <ExternalLink className="h-3 w-3" />
          </a>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <DateFilterBar />
          {isDeveloper && (
            <button
              type="button"
              onClick={() => checkWebsiteStatus(site.id)}
              className="wt-gradient-btn inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold text-white"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${site.status === 'Checking' ? 'animate-spin' : ''}`}
              />
              Check Status
            </button>
          )}
        </div>
      </div>

      <DemoBanner />

      {/* 7 Reusable Tabs */}
      <div className="flex gap-1 overflow-x-auto border-b border-slate-200 pb-px">
        {TABS.map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setActiveTab(tab)}
            className={`whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-medium transition ${
              activeTab === tab
                ? 'border-[#2563eb] text-[#2563eb]'
                : 'border-transparent text-slate-500 hover:text-[#212121]'
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      {activeTab === 'Overview' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div
              className="rounded-2xl p-4 text-white"
              style={{ background: 'linear-gradient(135deg, #2563eb 0%, #0a1630 100%)' }}
            >
              <p className="text-xs text-white/80">Uptime & Latency</p>
              <p className="mt-1 text-xl font-bold">
                {site.response_time ? `${site.response_time} ms` : 'Unavailable'}
              </p>
              <p className="mt-1 text-[11px] text-white/75">
                HTTP {site.http_status_code ?? '—'} • {site.last_checked}
              </p>
            </div>
            <div className="rounded-2xl border border-slate-200 p-4">
              <p className="text-xs text-slate-500">Visitors (Live: {siteLiveUsers})</p>
              <p className="mt-1 text-2xl font-bold">{site.visitors.toLocaleString()}</p>
            </div>
            <div className="rounded-2xl border border-slate-200 p-4">
              <p className="text-xs text-slate-500">Page Views</p>
              <p className="mt-1 text-2xl font-bold">{site.page_views.toLocaleString()}</p>
            </div>
            <div className="rounded-2xl border border-slate-200 p-4">
              <p className="text-xs text-slate-500">Button Clicks</p>
              <p className="mt-1 text-2xl font-bold">
                {(clickAnalytics ? clickAnalytics.total_button_clicks : site.button_clicks).toLocaleString()}
              </p>
            </div>
            <div className="rounded-2xl border border-slate-200 p-4">
              <p className="text-xs text-slate-500">Confirmed Leads</p>
              <p className="mt-1 text-2xl font-bold text-emerald-600">{site.leads}</p>
              <p className="mt-0.5 text-[11px] text-slate-400">
                Conv. Rate: {conversionRate !== null ? `${conversionRate}%` : 'N/A'}
              </p>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 p-5">
            <h2 className="mb-3 text-base font-semibold text-[#212121]">Visitor &amp; Page View Trend (GA4 Snapshot)</h2>
            <div className="h-64 w-full">
              {(() => {
                const ga4Trend =
                  (analyticsDetail?.ga4?.connected &&
                    (analyticsDetail.ga4.data as { trend?: Array<{ date: string; users: number; page_views: number }> } | null)
                      ?.trend) ||
                  [];
                if (analyticsLoading) {
                  return (
                    <div className="flex h-full items-center justify-center text-xs text-slate-500">
                      Loading snapshot trend...
                    </div>
                  );
                }
                if (ga4Trend.length === 0) {
                  return (
                    <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-200 text-xs text-slate-500">
                      {analyticsDetail?.ga4?.status === 'Not Configured'
                        ? 'GA4 is not configured for this website.'
                        : analyticsDetail?.ga4?.error || 'No GA4 trend snapshot synced yet.'}
                    </div>
                  );
                }
                return (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart
                      data={ga4Trend.map((pt) => ({
                        label: pt.date,
                        visitors: pt.users,
                        pageViews: pt.page_views,
                      }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 12, fill: '#64748b' }} />
                      <YAxis tick={{ fontSize: 12, fill: '#64748b' }} />
                      <Tooltip />
                      <Area type="monotone" dataKey="visitors" name="GA4 Users" stroke="#2563eb" fill="#dbeafe" />
                      <Area type="monotone" dataKey="pageViews" name="GA4 Page Views" stroke="#60a5fa" fill="transparent" />
                    </AreaChart>
                  </ResponsiveContainer>
                );
              })()}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 p-5">
            <h2 className="mb-3 text-base font-semibold text-[#212121]">Integration Sync History</h2>
            {siteSyncHistory.length === 0 ? (
              <p className="text-xs text-slate-400">No integration sync history recorded for this website yet.</p>
            ) : (
              <div className="space-y-1.5 text-xs">
                {siteSyncHistory.slice(0, 8).map((h) => (
                  <div key={h.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 py-1.5 last:border-0">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold uppercase text-[#212121]">{h.provider}</span>
                      <span className={h.connected ? 'text-emerald-600' : 'text-red-600'}>{h.status}</span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">{h.triggered_by}</span>
                    </div>
                    <span className="text-slate-500">{new Date(h.synced_at).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === 'Visitor Analytics' && (
        <div className="space-y-6">
          {analyticsLoading ? (
            <div className="rounded-2xl border border-slate-200 p-6 text-sm text-slate-500">
              Loading GA4 &amp; GTM analytics...
            </div>
          ) : analyticsDetail ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-blue-100 bg-blue-50/50 px-4 py-3 text-xs">
                <span className="font-medium text-[#0a1630]">
                  First-Party Live Visitors on <strong>{site.domain}</strong>
                </span>
                <span className="rounded-full bg-[#2563eb] px-3 py-0.5 font-bold text-white">
                  {siteLiveUsers} Active Now
                </span>
              </div>
              <GA4Dashboard
                ga4={analyticsDetail.ga4}
                websiteId={site.id}
                syncing={syncingGa4}
                onSyncGa4={async () => {
                  setSyncingGa4(true);
                  try {
                    const res = await analyticsApi.post<{ ga4: AnalyticsWebsiteDetailData['ga4'] }>(
                      `/website/${site.id}/refresh/`,
                      {},
                      {
                        params: {
                          provider: 'ga4',
                          date_range: dateRange,
                          ...(dateRange === 'custom' ? { start_date: customStartDate, end_date: customEndDate } : {}),
                        },
                        headers: { 'X-User-Role': currentRole },
                      }
                    );
                    if (res.data.ga4) {
                      setAnalyticsDetail((prev) => (prev ? { ...prev, ga4: res.data.ga4 } : prev));
                    }
                  } finally {
                    setSyncingGa4(false);
                  }
                }}
              />
              <GTMDashboard gtm={analyticsDetail.gtm} />
            </>
          ) : (
            <div className="rounded-2xl border border-slate-200 p-5 text-sm text-slate-500">
              GA4 Measurement ID: <strong>{site.tracking.ga4_measurement_id || 'Not Configured'}</strong>
              {' '}• Active Live Users: <strong>{site.live_users}</strong>
            </div>
          )}
        </div>
      )}

      {activeTab === 'Search Console' && (
        <GSCDashboard gsc={analyticsDetail?.gsc} />
      )}

      {activeTab === 'Page Views' && (
        <div className="rounded-2xl border border-slate-200 p-5">
          <h2 className="mb-3 text-base font-semibold text-[#212121]">Top Pages</h2>
          <div className="space-y-2 text-sm">
            {trackedPages.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-3 py-2.5">Page URL</th>
                      <th className="px-3 py-2.5">Page Views</th>
                      <th className="px-3 py-2.5">Unique Visitors</th>
                      <th className="px-3 py-2.5">Sessions</th>
                      <th className="px-3 py-2.5">New / Returning</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {trackedPages.map((row) => (
                      <tr key={row.page_url}>
                        <td className="px-3 py-2.5 font-medium text-[#212121]">{row.page_url}</td>
                        <td className="px-3 py-2.5 font-bold text-[#2563eb]">{row.page_views}</td>
                        <td className="px-3 py-2.5">{row.unique_visitors}</td>
                        <td className="px-3 py-2.5">{row.sessions}</td>
                        <td className="px-3 py-2.5">{row.new_visitors} / {row.returning_visitors}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : topPages.length > 0 ? (
              topPages.map((row) => (
                <div key={row.page_url} className="flex justify-between rounded-xl bg-slate-50 px-4 py-2.5">
                  <span className="font-medium text-[#212121]">{row.page_url}</span>
                  <span className="font-semibold text-[#2563eb]">{row.views.toLocaleString()}</span>
                </div>
              ))
            ) : (
              <p className="text-xs text-slate-500">
                No page views recorded yet. Total tracked page views: {site.page_views.toLocaleString()}
              </p>
            )}
          </div>
        </div>
      )}

      {activeTab === 'Button Clicks' && (
        <div className="space-y-4 rounded-2xl border border-slate-200 p-5">
          <div>
            <h2 className="mb-2 text-base font-semibold text-[#212121]">Button Clicks &amp; Intent Events</h2>
            <p className="text-xs text-slate-500">
              Phone, WhatsApp, and Email clicks are tracked as lead-intent events—not automatically counted as confirmed leads.
            </p>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200 p-4">
              <div className="text-xs text-slate-500">Total Button Clicks</div>
              <div className="mt-1 text-2xl font-bold">
                {(clickAnalytics ? clickAnalytics.total_button_clicks : site.button_clicks).toLocaleString()}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 p-4">
              <div className="text-xs text-slate-500">Most Clicked Button</div>
              <div className="mt-1 truncate text-base font-bold text-[#212121]">
                {clickAnalytics?.most_clicked_button ? clickAnalytics.most_clicked_button.label : 'None'}
              </div>
              <div className="text-[11px] text-slate-400">
                {clickAnalytics?.most_clicked_button ? `${clickAnalytics.most_clicked_button.clicks} clicks` : 'No clicks in period'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 p-4">
              <div className="text-xs text-slate-500">Lead-Intent Clicks</div>
              <div className="mt-1 text-2xl font-bold text-[#2563eb]">
                {(clickAnalytics ? clickAnalytics.intent_clicks : site.intent_clicks).toLocaleString()}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 p-4">
              <div className="text-xs text-slate-500">Confirmed Form Leads</div>
              <div className="mt-1 text-2xl font-bold text-emerald-600">{site.leads}</div>
            </div>
          </div>

          
        </div>
      )}

      {activeTab === 'Lead Generation' && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 p-4">
              <div className="text-xs text-slate-500">Confirmed Leads</div>
              <div className="mt-1 text-2xl font-bold text-emerald-600">{site.leads}</div>
            </div>
            <div className="rounded-2xl border border-slate-200 p-4">
              <div className="text-xs text-slate-500">Lead-Intent Clicks</div>
              <div className="mt-1 text-2xl font-bold text-[#2563eb]">{site.intent_clicks}</div>
            </div>
            <div className="rounded-2xl border border-slate-200 p-4">
              <div className="text-xs text-slate-500">Conversion Rate</div>
              <div className="mt-1 text-2xl font-bold">
                {conversionRate !== null ? `${conversionRate}%` : 'Insufficient Visitors'}
              </div>
            </div>
          </div>

          {isDeveloper && (
            <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-slate-200 bg-slate-50 p-3">
              <span className="text-xs font-semibold text-[#212121]">Log Lead Event:</span>
              <select
                value={leadEventType}
                onChange={(e) => setLeadEventType(e.target.value as LeadEventType)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="Contact Form">Contact Form (Confirmed Lead)</option>
                <option value="Enquiry Form">Enquiry Form (Confirmed Lead)</option>
                <option value="Request a Quote">Request a Quote (Confirmed Lead)</option>
                <option value="Appointment Request">Appointment Request (Confirmed Lead)</option>
                <option value="Confirmed Lead">Confirmed Lead</option>
                <option value="Phone Click">Phone Click (Lead Intent)</option>
                <option value="WhatsApp Click">WhatsApp Click (Lead Intent)</option>
                <option value="Email Click">Email Click (Lead Intent)</option>
              </select>
              <input
                value={leadLandingPage}
                onChange={(e) => setLeadLandingPage(e.target.value)}
                placeholder="/contact-us"
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
              />
              <button
                type="button"
                onClick={() =>
                  addLeadEvent({
                    website_id: site.id,
                    event_type: leadEventType,
                    landing_page: leadLandingPage || '/',
                    source: 'google',
                    medium: 'organic',
                  })
                }
                className="wt-gradient-btn rounded-lg px-3 py-1.5 text-xs font-semibold text-white"
              >
                Record Event
              </button>
            </div>
          )}

          <div className="overflow-hidden rounded-2xl border border-slate-200">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Event Type</th>
                  <th className="px-4 py-3">Classification</th>
                  <th className="px-4 py-3">Landing Page</th>
                  <th className="px-4 py-3">Source / Medium</th>
                  <th className="px-4 py-3">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {siteLeads.map((ev) => (
                  <tr key={ev.id}>
                    <td className="px-4 py-3 font-medium">{ev.event_type}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                          ev.is_confirmed_lead
                            ? 'bg-emerald-50 text-emerald-700'
                            : 'bg-blue-50 text-[#2563eb]'
                        }`}
                      >
                        {ev.is_confirmed_lead ? 'Confirmed Lead' : 'Lead Intent'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{ev.landing_page}</td>
                    <td className="px-4 py-3 text-slate-600">
                      {ev.source} / {ev.medium}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">{ev.created_at}</td>
                  </tr>
                ))}
                {siteLeads.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                      No sample lead events recorded for this website yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === 'Heatmaps' && (
        <div className="space-y-6">
          <InAppHeatmap
            websiteId={site.id}
            dateRange={dateRange}
            customStartDate={customStartDate}
            customEndDate={customEndDate}
          />
          {analyticsDetail && <ClarityDashboard clarity={analyticsDetail.clarity} />}
        </div>
      )}
    </div>
  );
}
