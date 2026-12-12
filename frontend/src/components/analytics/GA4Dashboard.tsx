import { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { analyticsApi, type GA4RealtimeData, type ServiceResult } from '../../api/analyticsApi';

interface GA4DashboardProps {
  ga4: ServiceResult<Record<string, unknown>>;
  websiteId?: number;
  onSyncGa4?: () => void;
  syncing?: boolean;
}

export function GA4Dashboard({ ga4, websiteId, onSyncGa4, syncing }: GA4DashboardProps) {
  const [realtime, setRealtime] = useState<GA4RealtimeData | null>(null);
  const [rtLoading, setRtLoading] = useState(false);
  const [rtError, setRtError] = useState('');

  const handleRefreshRealtime = useCallback(async (force = false) => {
    if (!websiteId) return;
    setRtLoading(true);
    setRtError('');
    try {
      const res = await analyticsApi.get<ServiceResult<GA4RealtimeData>>(
        `/website/${websiteId}/ga4/realtime/`,
        force ? { params: { refresh: 1 } } : undefined
      );
      if (res.data.connected && res.data.data) {
        setRealtime(res.data.data);
      } else {
        setRtError(res.data.error || 'Unable to fetch realtime users.');
      }
    } catch {
      setRtError('Failed to fetch GA4 realtime data.');
    } finally {
      setRtLoading(false);
    }
  }, [websiteId]);

  useEffect(() => {
    if (!websiteId || !ga4.connected) return;
    handleRefreshRealtime(false);
    const timer = window.setInterval(() => handleRefreshRealtime(false), 60000);
    return () => window.clearInterval(timer);
  }, [websiteId, ga4.connected, handleRefreshRealtime]);

  const raw = (ga4.data || {}) as Record<string, unknown>;
  const propId = String(raw.property_id || '');
  const measId = String(raw.measurement_id || '');

  if (!ga4.connected || !ga4.data) {
    return (
      <div className="rounded-2xl border border-amber-200 bg-amber-50/50 p-5 text-xs text-slate-700">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="font-semibold text-[#212121]">GA4 Status: {ga4.status}</div>
          {onSyncGa4 && (
            <button
              type="button"
              disabled={syncing}
              onClick={onSyncGa4}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-[#212121] hover:border-[#2563eb] hover:text-[#2563eb] disabled:opacity-50"
            >
              <RefreshCw className={`h-3 w-3 ${syncing ? 'animate-spin' : ''}`} />
              {syncing ? 'Syncing GA4...' : 'Sync GA4'}
            </button>
          )}
        </div>
        {propId && (
          <div className="mt-1 text-slate-600">
            Property ID: <strong>{propId}</strong>
            {measId && <> • Measurement ID: <strong>{measId}</strong></>}
          </div>
        )}
        <p className="mt-1">{ga4.error || 'GA4 Property ID or credentials not configured.'}</p>
      </div>
    );
  }

  const d = ga4.data as Record<string, unknown>;
  const trend = (d.trend as Array<{ date: string; users: number; page_views: number }>) || [];
  const sources = (d.traffic_sources as Array<{ channel: string; sessions: number; users: number }>) || [];
  const countries = (d.countries as Array<{ country: string; users: number }>) || [];
  const devices = (d.devices as Array<{ device: string; users: number }>) || [];
  const topPages = (d.top_pages as Array<{ page: string; page_views: number; users: number; sessions: number }>) || [];
  const landingPages = (d.landing_pages as Array<{ page: string; sessions: number; page_views: number }>) || [];
  const events = (d.events as Array<{ event_name: string; event_count: number; users: number }>) || [];
  const activeUsersDisplay = realtime
    ? realtime.active_users.toLocaleString()
    : rtError
      ? 'Unavailable'
      : d.active_users != null
        ? Number(d.active_users).toLocaleString()
        : 'Unavailable';
  const keyEventsValue = Number(d.key_events ?? d.conversions ?? 0);

  const metrics = [
    { label: 'Total Users', value: Number(d.total_users || 0).toLocaleString() },
    { label: realtime ? 'Active Users (Live)' : 'Active Users (Realtime)', value: activeUsersDisplay },
    { label: 'New Users', value: Number(d.new_users || 0).toLocaleString() },
    { label: 'Sessions', value: Number(d.sessions || 0).toLocaleString() },
    { label: 'Page Views', value: Number(d.page_views || 0).toLocaleString() },
    { label: 'Engagement Rate', value: `${d.engagement_rate ?? 0}%` },
    { label: 'Avg. Engagement (s)', value: `${d.avg_engagement_time_sec ?? 0}s` },
    { label: 'Organic Traffic', value: Number(d.organic_traffic || 0).toLocaleString() },
    { label: 'Events / Key Events', value: `${Number(d.event_count || 0).toLocaleString()} / ${keyEventsValue.toLocaleString()}` },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
        <span>Reporting Period: <strong>{ga4.reporting_period}</strong></span>
        <div className="flex flex-wrap items-center gap-2">
          <span>Last Fetched: <strong>{ga4.last_fetched ? new Date(ga4.last_fetched).toLocaleString() : '—'}</strong></span>
          {websiteId && (
            <button
              type="button"
              disabled={rtLoading}
              onClick={() => handleRefreshRealtime(true)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-[#212121] hover:border-[#2563eb] hover:text-[#2563eb] disabled:opacity-50"
            >
              <RefreshCw className={`h-3 w-3 ${rtLoading ? 'animate-spin' : ''}`} />
              {rtLoading ? 'Checking...' : 'Refresh Realtime'}
            </button>
          )}
          {onSyncGa4 && (
            <button
              type="button"
              disabled={syncing}
              onClick={onSyncGa4}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-[#212121] hover:border-[#2563eb] hover:text-[#2563eb] disabled:opacity-50"
            >
              <RefreshCw className={`h-3 w-3 ${syncing ? 'animate-spin' : ''}`} />
              {syncing ? 'Syncing...' : 'Sync GA4'}
            </button>
          )}
        </div>
      </div>
      {rtError && <p className="text-xs text-red-600">{rtError}</p>}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {metrics.map((m) => (
          <div key={m.label} className="rounded-xl border border-slate-200 bg-white p-3.5">
            <div className="text-[11px] text-slate-500">{m.label}</div>
            <div className="mt-1 text-lg font-bold text-[#212121]">{m.value}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 p-4">
          <h3 className="mb-3 text-sm font-semibold text-[#212121]">Visitor Trends</h3>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip />
                <Area type="monotone" dataKey="users" name="Users" stroke="#2563eb" fill="#dbeafe" />
                <Area type="monotone" dataKey="page_views" name="Page Views" stroke="#60a5fa" fill="transparent" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 p-4">
          <h3 className="mb-3 text-sm font-semibold text-[#212121]">Traffic Sources</h3>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sources}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="channel" tick={{ fontSize: 10, fill: '#64748b' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip cursor={{ fill: 'rgba(37, 99, 235, 0.06)', stroke: 'none', strokeWidth: 0 }} />
                <Bar dataKey="sessions" name="Sessions" fill="#2563eb" barSize={40} radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 p-4 text-xs">
          <h3 className="mb-2 font-semibold text-[#212121]">Top Countries</h3>
          {countries.map((c) => (
            <div key={c.country} className="flex justify-between py-1 border-b border-slate-100 last:border-0">
              <span>{c.country}</span><strong>{c.users}</strong>
            </div>
          ))}
        </div>
        <div className="rounded-2xl border border-slate-200 p-4 text-xs">
          <h3 className="mb-2 font-semibold text-[#212121]">Devices</h3>
          {devices.map((dev) => (
            <div key={dev.device} className="flex justify-between py-1 border-b border-slate-100 last:border-0">
              <span className="capitalize">{dev.device}</span><strong>{dev.users}</strong>
            </div>
          ))}
        </div>
        <div className="rounded-2xl border border-slate-200 p-4 text-xs">
          <h3 className="mb-2 font-semibold text-[#212121]">Top Landing Pages</h3>
          {landingPages.length === 0 ? (
            <p className="text-slate-400">No landing page data for this period.</p>
          ) : (
            landingPages.map((lp) => (
              <div key={lp.page} className="flex justify-between gap-2 py-1 border-b border-slate-100 last:border-0">
                <span className="truncate">{lp.page}</span><strong>{lp.sessions}</strong>
              </div>
            ))
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 p-4 text-xs">
          <h3 className="mb-2 font-semibold text-[#212121]">Top Pages (GA4)</h3>
          {topPages.length === 0 ? (
            <p className="text-slate-400">No page path data for this period.</p>
          ) : (
            <div className="space-y-1">
              {topPages.map((pg) => (
                <div key={pg.page} className="flex justify-between gap-2 py-1 border-b border-slate-100 last:border-0">
                  <span className="truncate font-medium text-[#212121]">{pg.page}</span>
                  <span className="shrink-0 text-slate-500">{pg.page_views.toLocaleString()} views • {pg.users.toLocaleString()} users</span>
                </div>
              ))}
            </div>
          )}
        </div>
        <div className="rounded-2xl border border-slate-200 p-4 text-xs">
          <h3 className="mb-2 font-semibold text-[#212121]">Top Events (GA4)</h3>
          {events.length === 0 ? (
            <p className="text-slate-400">No event data for this period.</p>
          ) : (
            <div className="space-y-1">
              {events.map((ev) => (
                <div key={ev.event_name} className="flex justify-between gap-2 py-1 border-b border-slate-100 last:border-0">
                  <span className="truncate font-medium text-[#212121]">{ev.event_name}</span>
                  <span className="shrink-0 text-slate-500">{ev.event_count.toLocaleString()} events • {ev.users.toLocaleString()} users</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
