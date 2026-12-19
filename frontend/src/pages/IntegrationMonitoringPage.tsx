import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowUpDown,
  CheckCircle2,
  Clock,
  ExternalLink,
  RefreshCw,
  Search,
  Server,
} from 'lucide-react';
import {
  analyticsApi,
  type MonitoringResponse,
  type SyncHistoryResponse,
} from '../api/analyticsApi';
import { IntegrationStatus } from '../components/analytics/IntegrationStatus';
import { useTracker } from '../context/TrackerContext';

type ProviderKey = 'ga4' | 'gtm' | 'gsc' | 'clarity';

const PROVIDER_LABELS: Record<ProviderKey, string> = {
  ga4: 'Google Analytics 4',
  gtm: 'Google Tag Manager',
  gsc: 'Google Search Console',
  clarity: 'Microsoft Clarity',
};

function fmtTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString();
}

export function IntegrationMonitoringPage() {
  const { currentRole } = useTracker();
  const isDeveloper = currentRole === 'Developer';

  const [monitoring, setMonitoring] = useState<MonitoringResponse | null>(null);
  const [historyData, setHistoryData] = useState<SyncHistoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Table filters & pagination
  const [search, setSearch] = useState('');
  const [providerFilter, setProviderFilter] = useState<'all' | ProviderKey>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'Connected' | 'Error' | 'Never Synced' | 'Not Configured'>('all');
  const [trackingFilter, setTrackingFilter] = useState<'all' | 'enabled' | 'disabled'>('all');
  const [sortBy, setSortBy] = useState<'latest_desc' | 'latest_asc' | 'domain_asc'>('latest_desc');
  const [sitePage, setSitePage] = useState(1);
  const sitePageSize = 10;

  // History filters & pagination
  const [histProvider, setHistProvider] = useState<'all' | ProviderKey>('all');
  const [histPage, setHistPage] = useState(1);

  // Manual sync controls
  const [syncWebsiteId, setSyncWebsiteId] = useState<string>('');
  const [syncProvider, setSyncProvider] = useState<ProviderKey>('ga4');
  const [syncing, setSyncing] = useState(false);
  const [syncFeedback, setSyncFeedback] = useState<{ ok: boolean; text: string } | null>(null);

  const loadMonitoring = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await analyticsApi.get<MonitoringResponse>('/monitoring/');
      setMonitoring(res.data);
      if (res.data.websites.length > 0) {
        setSyncWebsiteId((prev) => prev || String(res.data.websites[0].website_id));
      }
    } catch {
      setError('Unable to load integration monitoring data from PostgreSQL.');
    } finally {
      setLoading(false);
    }
  }, []);

  const loadHistory = useCallback(async () => {
    try {
      const res = await analyticsApi.get<SyncHistoryResponse>('/sync-history/', {
        params: {
          page: histPage,
          page_size: 10,
          ...(histProvider !== 'all' ? { provider: histProvider } : {}),
        },
      });
      setHistoryData(res.data);
    } catch {
      // Keep UI functional even if history fails independently
    }
  }, [histPage, histProvider]);

  useEffect(() => {
    loadMonitoring();
  }, [loadMonitoring]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const handleManualSync = async (websiteIdOverride?: number, providerOverride?: ProviderKey) => {
    if (syncing) return;
    const targetWid = websiteIdOverride ?? Number(syncWebsiteId);
    const targetProv = providerOverride ?? syncProvider;
    if (!targetWid) return;

    setSyncing(true);
    setSyncFeedback(null);
    try {
      const res = await analyticsApi.post<Record<string, unknown>>(
        `/website/${targetWid}/refresh/`,
        {},
        {
          params: { provider: targetProv },
          headers: { 'X-User-Role': currentRole },
        }
      );
      const provRes = res.data[targetProv] as { connected?: boolean; status?: string; error?: string } | undefined;
      if (provRes && provRes.connected) {
        setSyncFeedback({
          ok: true,
          text: `${PROVIDER_LABELS[targetProv]} synced successfully for website #${targetWid}.`,
        });
      } else {
        setSyncFeedback({
          ok: false,
          text: provRes?.error || `Sync returned status: ${provRes?.status || 'Error'}`,
        });
      }
      await Promise.all([loadMonitoring(), loadHistory()]);
    } catch (err: unknown) {
      const axErr = err as { response?: { status?: number; data?: { detail?: string; error?: string } }; message?: string };
      const code = axErr?.response?.status;
      const reason = axErr?.response?.data?.detail || axErr?.response?.data?.error || axErr?.message;
      setSyncFeedback({
        ok: false,
        text: code
          ? `Manual sync failed (HTTP ${code}): ${reason || 'Request rejected.'}`
          : reason || 'Manual sync request failed.',
      });
    } finally {
      setSyncing(false);
    }
  };

  const filteredWebsites = useMemo(() => {
    if (!monitoring) return [];
    const q = search.trim().toLowerCase();
    const list = monitoring.websites.filter((w) => {
      if (q && !w.domain.toLowerCase().includes(q) && !w.website_name.toLowerCase().includes(q)) {
        return false;
      }
      if (trackingFilter === 'enabled' && !w.tracking_enabled) return false;
      if (trackingFilter === 'disabled' && w.tracking_enabled) return false;

      const checkKeys: ProviderKey[] = providerFilter === 'all' ? ['ga4', 'gtm', 'gsc', 'clarity'] : [providerFilter];
      if (statusFilter !== 'all') {
        if (!checkKeys.some((p) => w[p].status === statusFilter)) return false;
      } else if (providerFilter !== 'all') {
        if (w[providerFilter].status === 'Not Configured') return false;
      }
      return true;
    });

    return [...list].sort((a, b) => {
      if (sortBy === 'domain_asc') return a.domain.localeCompare(b.domain);
      const ta = a.last_successful_sync || '';
      const tb = b.last_successful_sync || '';
      return sortBy === 'latest_desc' ? tb.localeCompare(ta) : ta.localeCompare(tb);
    });
  }, [monitoring, search, trackingFilter, providerFilter, statusFilter, sortBy]);

  const totalSitePages = Math.max(1, Math.ceil(filteredWebsites.length / sitePageSize));
  const pagedWebsites = filteredWebsites.slice((sitePage - 1) * sitePageSize, sitePage * sitePageSize);
  const totalHistPages = historyData ? Math.max(1, Math.ceil(historyData.total / historyData.page_size)) : 1;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#212121]">Integration Monitoring</h1>
          <p className="text-sm text-slate-500">
            PostgreSQL-backed sync status, scheduler readiness, and audit history across all 35 websites
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            loadMonitoring();
            loadHistory();
          }}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-[#212121] hover:border-[#2563eb] hover:text-[#2563eb]"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Reload From DB
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {monitoring && (
        <>
          {/* Summary Cards */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
            {[
              { label: 'Total Websites', value: monitoring.summary.total_websites, accent: 'text-[#212121]' },
              { label: 'GA4 Connected', value: monitoring.summary.ga4_connected, accent: 'text-[#2563eb]' },
              { label: 'GTM Connected', value: monitoring.summary.gtm_connected, accent: 'text-[#2563eb]' },
              { label: 'GSC Connected', value: monitoring.summary.gsc_connected, accent: 'text-[#2563eb]' },
              { label: 'Clarity Configured', value: monitoring.summary.clarity_configured, accent: 'text-[#0a1630]' },
              { label: 'Successful Syncs', value: monitoring.summary.successful_syncs, accent: 'text-emerald-600' },
              { label: 'Sync Failures', value: monitoring.summary.recent_failures, accent: 'text-red-600' },
            ].map((card) => (
              <div key={card.label} className="rounded-2xl border border-slate-200 bg-white p-4">
                <div className="text-[11px] font-medium text-slate-500">{card.label}</div>
                <div className={`mt-1 text-2xl font-bold ${card.accent}`}>{card.value}</div>
              </div>
            ))}
          </div>

          {/* Provider Status Overview Cards */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
            {(['ga4', 'gtm', 'gsc', 'clarity'] as ProviderKey[]).map((key) => {
              const st = monitoring.providers[key];
              return (
                <div key={key} className="rounded-2xl border border-slate-200 bg-white p-4 text-xs">
                  <div className="flex items-center justify-between">
                    <h2 className="text-sm font-bold text-[#212121]">{PROVIDER_LABELS[key]}</h2>
                    <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-[#2563eb]">
                      {monitoring.scheduler.cadence[key]}
                    </span>
                  </div>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
                    <div className="rounded-lg bg-emerald-50 p-2">
                      <div className="text-[10px] text-emerald-700">Connected</div>
                      <div className="text-base font-bold text-emerald-700">{st.connected}</div>
                    </div>
                    <div className="rounded-lg bg-red-50 p-2">
                      <div className="text-[10px] text-red-700">Failed</div>
                      <div className="text-base font-bold text-red-700">{st.failed}</div>
                    </div>
                    <div className="rounded-lg bg-amber-50 p-2">
                      <div className="text-[10px] text-amber-700">Never Synced</div>
                      <div className="text-base font-bold text-amber-700">{st.never_synced}</div>
                    </div>
                    <div className="rounded-lg bg-slate-100 p-2">
                      <div className="text-[10px] text-slate-600">Unconfigured</div>
                      <div className="text-base font-bold text-slate-700">{st.not_configured}</div>
                    </div>
                  </div>
                  <div className="mt-3 text-[11px] text-slate-500">
                    Last Success: <strong className="text-[#212121]">{fmtTime(st.last_successful_sync)}</strong>
                  </div>
                  {st.recent_error && (
                    <div className="mt-2 flex items-start gap-1.5 rounded-lg bg-red-50 p-2 text-[11px] text-red-700">
                      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      <span className="line-clamp-2">
                        {st.recent_error_domain}: {st.recent_error}
                      </span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Scheduler Monitoring + Manual Sync */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 text-xs">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Server className="h-4 w-4 text-[#2563eb]" />
                  <h2 className="text-sm font-bold text-[#212121]">Scheduler Status</h2>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                    monitoring.scheduler.registered
                      ? 'bg-emerald-100 text-emerald-700'
                      : 'bg-amber-100 text-amber-800'
                  }`}
                >
                  {monitoring.scheduler.registered
                    ? `Registered (${monitoring.scheduler.registered_count} tasks)`
                    : 'Not Registered (Manual / CLI Only)'}
                </span>
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] text-slate-600">
                <div>GA4 Cadence: <strong>{monitoring.scheduler.cadence.ga4}</strong></div>
                <div>GTM Cadence: <strong>{monitoring.scheduler.cadence.gtm}</strong></div>
                <div>GSC Cadence: <strong>{monitoring.scheduler.cadence.gsc}</strong></div>
                <div>Clarity Cadence: <strong>{monitoring.scheduler.cadence.clarity}</strong></div>
              </div>
              <div className="mt-3 flex items-center gap-1.5 text-[11px] text-slate-500">
                <Clock className="h-3.5 w-3.5 text-[#2563eb]" />
                {monitoring.scheduler.last_scheduler_sync ? (
                  <span>
                    Last scheduler run: <strong>{monitoring.scheduler.last_scheduler_sync.domain}</strong> (
                    {monitoring.scheduler.last_scheduler_sync.provider.toUpperCase()} —{' '}
                    {monitoring.scheduler.last_scheduler_sync.status}) at{' '}
                    {fmtTime(monitoring.scheduler.last_scheduler_sync.synced_at)}
                  </span>
                ) : (
                  <span>No scheduler-attributed sync recorded yet.</span>
                )}
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 text-xs">
              <h2 className="text-sm font-bold text-[#212121]">Manual Synchronization</h2>
              <p className="mt-0.5 text-[11px] text-slate-500">
                Sync a single website and provider on demand without triggering bulk API calls.
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <select
                  value={syncWebsiteId}
                  onChange={(e) => setSyncWebsiteId(e.target.value)}
                  className="min-w-[190px] flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  aria-label="Select website to sync"
                >
                  {monitoring.websites.map((w) => (
                    <option key={w.website_id} value={w.website_id}>
                      {w.domain}
                    </option>
                  ))}
                </select>
                <select
                  value={syncProvider}
                  onChange={(e) => setSyncProvider(e.target.value as ProviderKey)}
                  className="rounded-xl border border-slate-200 px-3 py-2 text-xs"
                  aria-label="Select provider to sync"
                >
                  <option value="ga4">GA4</option>
                  <option value="gtm">GTM</option>
                  <option value="gsc">Search Console</option>
                  <option value="clarity">Clarity</option>
                </select>
                <button
                  type="button"
                  disabled={!isDeveloper || syncing || !syncWebsiteId}
                  onClick={() => handleManualSync()}
                  className="wt-gradient-btn inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} />
                  {syncing ? 'Syncing...' : 'Run Sync'}
                </button>
              </div>
              {syncFeedback && (
                <div
                  className={`mt-3 flex items-center gap-1.5 rounded-lg px-3 py-2 text-[11px] ${
                    syncFeedback.ok ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'
                  }`}
                >
                  {syncFeedback.ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <AlertCircle className="h-3.5 w-3.5" />}
                  <span>{syncFeedback.text}</span>
                </div>
              )}
            </div>
          </div>

          {/* Website Integration Table (all 35 websites) */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-bold text-[#212121]">
                Website Integrations ({filteredWebsites.length} / {monitoring.websites.length})
              </h2>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <div className="relative">
                  <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
                  <input
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value);
                      setSitePage(1);
                    }}
                    placeholder="Search domain..."
                    className="rounded-xl border border-slate-200 py-1.5 pl-8 pr-3 text-xs"
                  />
                </div>
                <select
                  value={providerFilter}
                  onChange={(e) => {
                    setProviderFilter(e.target.value as 'all' | ProviderKey);
                    setSitePage(1);
                  }}
                  className="rounded-xl border border-slate-200 px-2.5 py-1.5"
                >
                  <option value="all">All Providers</option>
                  <option value="ga4">GA4</option>
                  <option value="gtm">GTM</option>
                  <option value="gsc">Search Console</option>
                  <option value="clarity">Clarity</option>
                </select>
                <select
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value as typeof statusFilter);
                    setSitePage(1);
                  }}
                  className="rounded-xl border border-slate-200 px-2.5 py-1.5"
                >
                  <option value="all">All Statuses</option>
                  <option value="Connected">Connected</option>
                  <option value="Error">Error</option>
                  <option value="Never Synced">Never Synced</option>
                  <option value="Not Configured">Not Configured</option>
                </select>
                <select
                  value={trackingFilter}
                  onChange={(e) => {
                    setTrackingFilter(e.target.value as typeof trackingFilter);
                    setSitePage(1);
                  }}
                  className="rounded-xl border border-slate-200 px-2.5 py-1.5"
                >
                  <option value="all">Tracking: All</option>
                  <option value="enabled">Tracking Enabled</option>
                  <option value="disabled">Tracking Disabled</option>
                </select>
                <button
                  type="button"
                  onClick={() =>
                    setSortBy((prev) =>
                      prev === 'latest_desc' ? 'latest_asc' : prev === 'latest_asc' ? 'domain_asc' : 'latest_desc'
                    )
                  }
                  className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-2.5 py-1.5 font-medium text-slate-600 hover:border-[#2563eb]"
                >
                  <ArrowUpDown className="h-3.5 w-3.5" />
                  {sortBy === 'latest_desc' ? 'Newest Sync' : sortBy === 'latest_asc' ? 'Oldest Sync' : 'Domain A-Z'}
                </button>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                  <tr>
                    <th className="py-2.5 pr-3">Website</th>
                    <th className="py-2.5 pr-3">Tracking</th>
                    <th className="py-2.5 pr-3">GA4</th>
                    <th className="py-2.5 pr-3">GTM</th>
                    <th className="py-2.5 pr-3">GSC</th>
                    <th className="py-2.5 pr-3">Clarity</th>
                    <th className="py-2.5 pr-3">Last Sync</th>
                    <th className="py-2.5 pr-3">Last Result</th>
                    <th className="py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {pagedWebsites.map((w) => (
                    <tr key={w.website_id} className="hover:bg-slate-50/70">
                      <td className="py-2.5 pr-3">
                        <div className="font-semibold text-[#212121]">{w.domain}</div>
                        <div className="text-[11px] text-slate-400">{w.website_name}</div>
                      </td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            w.tracking_enabled ? 'bg-blue-50 text-[#2563eb]' : 'bg-slate-100 text-slate-500'
                          }`}
                        >
                          {w.tracking_enabled ? 'Enabled' : 'Disabled'}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3"><IntegrationStatus status={w.ga4.status} /></td>
                      <td className="py-2.5 pr-3"><IntegrationStatus status={w.gtm.status} /></td>
                      <td className="py-2.5 pr-3"><IntegrationStatus status={w.gsc.status} /></td>
                      <td className="py-2.5 pr-3">
                        <div className="space-y-1">
                          <IntegrationStatus
                            status={
                              w.clarity.status === 'Connected' && !w.clarity_metrics
                                ? 'Data Unavailable'
                                : w.clarity.status
                            }
                          />
                          {w.clarity_metrics && (
                            <div className="space-y-0.5 text-[10px] leading-snug text-slate-500">
                              <div>
                                Sess: <strong className="text-[#212121]">{w.clarity_metrics.sessions != null ? w.clarity_metrics.sessions : 'N/A'}</strong>
                                {' • '}Users: <strong className="text-[#212121]">{w.clarity_metrics.distinct_users != null ? w.clarity_metrics.distinct_users : 'N/A'}</strong>
                                {' • '}Scroll: <strong className="text-[#212121]">{w.clarity_metrics.scroll_depth != null ? `${w.clarity_metrics.scroll_depth}%` : 'N/A'}</strong>
                              </div>
                              <div>
                                Pages/Sess: <strong className="text-[#212121]">{w.clarity_metrics.pages_per_session != null ? w.clarity_metrics.pages_per_session : 'N/A'}</strong>
                                {' • '}Eng: <strong className="text-[#212121]">{w.clarity_metrics.engagement_time != null ? `${w.clarity_metrics.engagement_time}s` : 'N/A'}</strong>
                                {' • '}Dead: <strong className="text-[#212121]">{w.clarity_metrics.dead_clicks != null ? w.clarity_metrics.dead_clicks : 'N/A'}</strong>
                                {' • '}Rage: <strong className="text-[#212121]">{w.clarity_metrics.rage_clicks != null ? w.clarity_metrics.rage_clicks : 'N/A'}</strong>
                              </div>
                            </div>
                          )}
                          {w.clarity_quota?.used !== undefined && (
                            <div className="text-[10px] text-slate-400">
                              Quota: {w.clarity_quota.used}/{w.clarity_quota.limit ?? 10}
                            </div>
                          )}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3 text-[11px] text-slate-500">{fmtTime(w.last_successful_sync)}</td>
                      <td className="py-2.5 pr-3 text-[11px] text-slate-600">
                        {w.last_result ? `${w.last_result.provider.toUpperCase()}: ${w.last_result.status}` : 'Never Synced'}
                      </td>
                      <td className="py-2.5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <Link
                            to={`/website-traker/websites/${w.website_id}`}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:border-[#2563eb] hover:text-[#2563eb]"
                          >
                            Details <ExternalLink className="h-3 w-3" />
                          </Link>
                          {isDeveloper && (
                            <button
                              type="button"
                              disabled={syncing}
                              onClick={() => handleManualSync(w.website_id, 'ga4')}
                              className="rounded-lg border border-slate-200 p-1 text-slate-600 hover:border-[#2563eb] hover:text-[#2563eb] disabled:opacity-40"
                              title="Sync GA4"
                            >
                              <RefreshCw className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="mt-4 flex items-center justify-between text-xs text-slate-500">
              <span>
                Page {sitePage} of {totalSitePages}
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={sitePage <= 1}
                  onClick={() => setSitePage((p) => Math.max(1, p - 1))}
                  className="rounded-lg border border-slate-200 px-3 py-1 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={sitePage >= totalSitePages}
                  onClick={() => setSitePage((p) => Math.min(totalSitePages, p + 1))}
                  className="rounded-lg border border-slate-200 px-3 py-1 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          </div>

          {/* Sync History Table */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-[#212121]">
                Synchronization History ({historyData?.total ?? 0})
              </h2>
              <select
                value={histProvider}
                onChange={(e) => {
                  setHistProvider(e.target.value as 'all' | ProviderKey);
                  setHistPage(1);
                }}
                className="rounded-xl border border-slate-200 px-2.5 py-1.5 text-xs"
              >
                <option value="all">All Providers</option>
                <option value="ga4">GA4</option>
                <option value="gtm">GTM</option>
                <option value="gsc">Search Console</option>
                <option value="clarity">Clarity</option>
              </select>
            </div>

            {!historyData || historyData.history.length === 0 ? (
              <p className="text-xs text-slate-400">No synchronization history recorded yet.</p>
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-[11px] uppercase text-slate-500">
                      <tr>
                        <th className="py-2 pr-3">Website</th>
                        <th className="py-2 pr-3">Provider</th>
                        <th className="py-2 pr-3">Range</th>
                        <th className="py-2 pr-3">Status</th>
                        <th className="py-2 pr-3">Triggered By</th>
                        <th className="py-2 pr-3">Timestamp</th>
                        <th className="py-2">Error</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {historyData.history.map((h) => (
                        <tr key={h.id}>
                          <td className="py-2 pr-3 font-medium text-[#212121]">{h.domain}</td>
                          <td className="py-2 pr-3 uppercase text-slate-600">{h.provider}</td>
                          <td className="py-2 pr-3 text-slate-500">{h.date_range_key}</td>
                          <td className="py-2 pr-3"><IntegrationStatus status={h.status} /></td>
                          <td className="py-2 pr-3">
                            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">
                              {h.triggered_by}
                            </span>
                          </td>
                          <td className="py-2 pr-3 text-[11px] text-slate-500">{fmtTime(h.synced_at)}</td>
                          <td className="py-2 text-[11px] text-red-600">{h.error_message || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="mt-4 flex items-center justify-between text-xs text-slate-500">
                  <span>
                    Page {histPage} of {totalHistPages}
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={histPage <= 1}
                      onClick={() => setHistPage((p) => Math.max(1, p - 1))}
                      className="rounded-lg border border-slate-200 px-3 py-1 disabled:opacity-40"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={histPage >= totalHistPages}
                      onClick={() => setHistPage((p) => Math.min(totalHistPages, p + 1))}
                      className="rounded-lg border border-slate-200 px-3 py-1 disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>
        </>
      )}
    </div>
  );
}
