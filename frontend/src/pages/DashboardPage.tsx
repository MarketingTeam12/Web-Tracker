import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Eye,
  Globe,
  MousePointerClick,
  Target,
  Users,
  Zap,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { DateFilterBar } from '../components/DateFilterBar';
import { DemoBanner } from '../components/DemoBanner';
import { analyticsApi, type AnalyticsDashboardAggregateResponse } from '../api/analyticsApi';
import { apiClient } from '../api/client';
import { useRealtime } from '../context/RealtimeContext';
import { useTracker } from '../context/TrackerContext';

interface DashboardSummaryResponse {
  total_websites: number;
  live_websites: number;
  down_websites: number;
  unknown_websites: number;
  total_visitors: number;
  live_users: number;
  page_views: number;
  button_clicks: number;
  total_leads: number;
  intent_clicks: number;
  daily_trend: Array<{ date: string; page_views: number; visitors: number }>;
  page_views_by_website: Array<{
    website_id: number;
    website_name: string;
    domain: string;
    page_views: number;
    visitors: number;
  }>;
  storage_backend?: string;
}

export function DashboardPage() {
  const { websites, leadEvents, activityLogs, dateRange, customStartDate, customEndDate, backendConnected } = useTracker();
  const { liveVisitors, wsConnected } = useRealtime();
  const [summary, setSummary] = useState<DashboardSummaryResponse | null>(null);
  const [analyticsAgg, setAnalyticsAgg] = useState<AnalyticsDashboardAggregateResponse | null>(null);
  const [aggLoading, setAggLoading] = useState(true);
  const [liveUpdatedAt, setLiveUpdatedAt] = useState<string>('');

  useEffect(() => {
    let active = true;
    const params = {
      date_range: dateRange,
      ...(dateRange === 'custom' ? { start_date: customStartDate, end_date: customEndDate } : {}),
    };
    apiClient
      .get<DashboardSummaryResponse>('/dashboard/summary/', { params })
      .then((res) => {
        if (active) setSummary(res.data);
      })
      .catch(() => {});

    setAggLoading(true);
    analyticsApi
      .get<AnalyticsDashboardAggregateResponse>('/dashboard/', { params })
      .then((res) => {
        if (active) setAnalyticsAgg(res.data);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setAggLoading(false);
      });

    return () => {
      active = false;
    };
  }, [dateRange, customStartDate, customEndDate]);

  useEffect(() => {
    setLiveUpdatedAt(new Date().toLocaleTimeString());
  }, [liveVisitors, wsConnected]);

  const totalWebsites = summary?.total_websites ?? websites.length;
  const liveWebsites = summary?.live_websites ?? websites.filter((w) => w.status === 'Live').length;
  const downWebsites = summary?.down_websites ?? websites.filter((w) => w.status === 'Down').length;
  const unknownWebsites =
    summary?.unknown_websites ?? websites.filter((w) => w.status === 'Unknown' || w.status === 'Checking').length;

  // Deduplicate active live sessions by session_id
  const activeLiveSessions = Array.from(
    new Map(
      liveVisitors
        .filter((v) => v.status === 'Active')
        .map((v) => [v.session_id, v])
    ).values()
  );
  const liveByWebsite = Object.values(
    activeLiveSessions.reduce<Record<number, { website_id: number; domain: string; website_name: string; count: number }>>(
      (acc, v) => {
        if (!acc[v.website_id]) {
          acc[v.website_id] = {
            website_id: v.website_id,
            domain: v.domain,
            website_name: v.website_name,
            count: 0,
          };
        }
        acc[v.website_id].count += 1;
        return acc;
      },
      {}
    )
  ).sort((a, b) => b.count - a.count);

  const liveDataAvailable = backendConnected || wsConnected;
  const totalVisitors = summary ? summary.total_visitors : websites.reduce((acc, w) => acc + w.visitors, 0);
  const liveUsers = liveDataAvailable ? activeLiveSessions.length : null;
  const totalPageViews = summary ? summary.page_views : websites.reduce((acc, w) => acc + w.page_views, 0);
  const totalButtonClicks = summary ? summary.button_clicks : websites.reduce((acc, w) => acc + w.button_clicks, 0);
  const totalLeads = summary ? summary.total_leads : websites.reduce((acc, w) => acc + w.leads, 0);

  const summaryCards = [
    { label: 'Total Websites', value: totalWebsites, icon: Globe, tone: 'bg-blue-50 text-[#2563eb]' },
    { label: 'Live Websites', value: liveWebsites, icon: CheckCircle2, tone: 'bg-emerald-50 text-emerald-600' },
    { label: 'Down Websites', value: downWebsites, icon: AlertTriangle, tone: 'bg-red-50 text-red-600' },
    { label: 'Total Visitors', value: totalVisitors.toLocaleString(), icon: Users, tone: 'bg-sky-50 text-[#2563eb]' },
    { label: 'Live Users', value: liveUsers !== null ? liveUsers.toLocaleString() : 'Unavailable', icon: Zap, tone: 'bg-indigo-50 text-indigo-600' },
    { label: 'Page Views', value: totalPageViews.toLocaleString(), icon: Eye, tone: 'bg-blue-50 text-[#2563eb]' },
    { label: 'Button Clicks', value: totalButtonClicks.toLocaleString(), icon: MousePointerClick, tone: 'bg-slate-100 text-[#0a1630]' },
    { label: 'Total Leads', value: totalLeads.toLocaleString(), icon: Target, tone: 'bg-emerald-50 text-emerald-700' },
  ];

  const ga4Top = (analyticsAgg?.websites ?? [])
    .filter((w) => w.ga4 && w.ga4.total_users !== null)
    .sort((a, b) => (b.ga4?.total_users ?? 0) - (a.ga4?.total_users ?? 0))
    .slice(0, 5)
    .map((w) => ({
      id: w.website_id,
      name: w.website_name,
      domain: w.domain,
      visitors: w.ga4?.total_users ?? 0,
    }));
  const summaryTop = (summary?.page_views_by_website ?? [])
    .slice()
    .sort((a, b) => b.visitors - a.visitors)
    .slice(0, 5)
    .map((w) => ({
      id: w.website_id,
      name: w.website_name,
      domain: w.domain,
      visitors: w.visitors,
    }));
  const topByVisitors =
    ga4Top.length > 0
      ? ga4Top
      : summaryTop.length > 0
      ? summaryTop
      : [...websites].sort((a, b) => b.visitors - a.visitors).slice(0, 5);
  const topByLeads = [...websites].sort((a, b) => b.leads - a.leads).slice(0, 5);

  const toDateSortKey = (raw: string): string => {
    const clean = (raw || '').split(',')[0].trim();
    if (/^\d{4}-\d{2}-\d{2}/.test(clean)) return clean.slice(0, 10);
    if (/^\d{8}$/.test(clean)) return `${clean.slice(0, 4)}-${clean.slice(4, 6)}-${clean.slice(6, 8)}`;
    const slash = clean.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
    if (slash) {
      const a = Number(slash[1]);
      const b = Number(slash[2]);
      const y = slash[3];
      // Support both DD/MM/YYYY (en-IN/GB) and MM/DD/YYYY (en-US)
      const day = a > 12 ? a : b > 12 ? b : a;
      const month = a > 12 ? b : b > 12 ? a : b;
      return `${y}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
    }
    const parsed = new Date(raw);
    if (!Number.isNaN(parsed.getTime())) {
      return parsed.toISOString().slice(0, 10);
    }
    return clean;
  };

  const formatChartDate = (sortKey: string): string => {
    const m = sortKey.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (!m) return sortKey;
    const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  };

  const visitorChartData = (
    summary?.daily_trend?.length
      ? summary.daily_trend.map((d) => {
          const sortKey = toDateSortKey(d.date);
          return { sortKey, label: formatChartDate(sortKey), visitors: d.visitors, pageViews: d.page_views };
        })
      : (analyticsAgg?.ga4.daily_trend ?? []).map((d) => {
          const sortKey = toDateSortKey(d.date);
          return { sortKey, label: formatChartDate(sortKey), visitors: d.users, pageViews: d.page_views };
        })
  ).sort((a, b) => a.sortKey.localeCompare(b.sortKey));

  const leadChartData = Object.entries(
    leadEvents.reduce<Record<string, { sortKey: string; label: string; confirmedLeads: number; intentClicks: number }>>(
      (acc, ev) => {
        const sortKey = toDateSortKey(ev.created_at);
        if (!acc[sortKey]) {
          acc[sortKey] = { sortKey, label: formatChartDate(sortKey), confirmedLeads: 0, intentClicks: 0 };
        }
        if (ev.is_confirmed_lead) acc[sortKey].confirmedLeads += 1;
        else acc[sortKey].intentClicks += 1;
        return acc;
      },
      {}
    )
  )
    .map(([, v]) => v)
    .sort((a, b) => a.sortKey.localeCompare(b.sortKey));

  const statusChartData = [
    { name: 'Live', value: liveWebsites, color: '#10b981' },
    { name: 'Down', value: downWebsites, color: '#ef4444' },
    { name: 'Other', value: unknownWebsites, color: '#94a3b8' },
  ];

  const performanceData = websites
    .filter((w) => w.response_time !== null)
    .slice(0, 6)
    .map((w) => ({ name: w.domain, url: w.url || `https://${w.domain}`, ms: w.response_time || 0 }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-[#212121]">Dashboard</h1>
          <p className="text-sm text-slate-500">
            Overall monitoring, visitor analytics, and lead generation across {totalWebsites} websites
          </p>
        </div>
        <DateFilterBar />
      </div>

      <DemoBanner />

      {/* 8 Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {summaryCards.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className="flex items-center justify-between rounded-2xl border border-slate-200 bg-white p-4 shadow-xs transition hover:border-[#2563eb]/40"
            >
              <div>
                <p className="text-xs font-medium text-slate-500">{card.label}</p>
                <p className="mt-1 text-2xl font-bold text-[#212121]">{card.value}</p>
              </div>
              <div className={`flex h-11 w-11 items-center justify-center rounded-xl ${card.tone}`}>
                <Icon className="h-5 w-5" />
              </div>
            </div>
          );
        })}
      </div>

      {/* Live Users Breakdown Across Tracked Websites */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-[#212121]">Live Users Across Websites</h2>
            <p className="text-xs text-slate-500">
              Real-time active visitor sessions (updates automatically via WebSocket)
            </p>
          </div>
          <div className="flex items-center gap-3 text-xs">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-semibold ${
                wsConnected ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'
              }`}
            >
              <span className={`h-2 w-2 rounded-full ${wsConnected ? 'bg-emerald-500 animate-pulse' : 'bg-amber-500'}`} />
              {wsConnected ? 'Live WebSocket' : 'Offline / Reconnecting'}
            </span>
            <span className="text-slate-500">
              Total Live Users: <strong className="text-[#2563eb]">{liveUsers !== null ? liveUsers : 'Unavailable'}</strong>
            </span>
            {liveUpdatedAt && <span className="text-slate-400">Updated: {liveUpdatedAt}</span>}
          </div>
        </div>
        {!liveDataAvailable ? (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800">
            Live visitor data is currently unavailable. Check backend/WebSocket connectivity.
          </div>
        ) : liveByWebsite.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 px-4 py-3 text-xs text-slate-500">
            0 active visitors right now across tracked websites.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {liveByWebsite.map((item) => (
              <Link
                key={item.website_id}
                to={`/website-traker/websites/${item.website_id}`}
                className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-xs transition hover:border-[#2563eb] hover:bg-blue-50/40"
              >
                <div className="min-w-0">
                  <div className="truncate font-semibold text-[#212121]">{item.domain}</div>
                  <div className="truncate text-[11px] text-slate-500">{item.website_name}</div>
                </div>
                <span className="ml-2 shrink-0 rounded-full bg-[#2563eb] px-2.5 py-0.5 text-xs font-bold text-white">
                  {item.count}
                </span>
              </Link>
            ))}
          </div>
        )}
      </div>

      {/* PostgreSQL GA4 / GSC / GTM / Clarity Snapshot Summary */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-[#212121]">
              GA4, Search Console, GTM &amp; Clarity (PostgreSQL Snapshots)
            </h2>
            <p className="text-xs text-slate-500">
              Period: <strong>{analyticsAgg?.date_range.label ?? dateRange}</strong>
              {' · '}Last sync:{' '}
              <strong>
                {analyticsAgg?.last_successful_sync
                  ? new Date(analyticsAgg.last_successful_sync).toLocaleString()
                  : 'Never'}
              </strong>
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {(analyticsAgg?.ga4.stale_websites ?? 0) > 0 || (analyticsAgg?.gsc.stale_websites ?? 0) > 0 ? (
              <span className="rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-700">
                Stale snapshots: {(analyticsAgg?.ga4.stale_websites ?? 0) + (analyticsAgg?.gsc.stale_websites ?? 0)}
              </span>
            ) : null}
            <Link
              to="/website-traker/websites"
              className="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-[#2563eb] hover:bg-blue-100"
            >
              Manage 35 Connections
            </Link>
          </div>
        </div>

        {aggLoading && !analyticsAgg ? (
          <div className="py-6 text-center text-xs text-slate-500">Loading PostgreSQL analytics snapshots...</div>
        ) : (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
            <div className="rounded-xl bg-emerald-50/70 p-3">
              <p className="text-[11px] font-medium text-emerald-700">
                GA4 Live Users ({analyticsAgg?.ga4.included_websites ?? 0}/{analyticsAgg?.total_websites ?? 35})
              </p>
              <p className="mt-1 text-lg font-bold text-emerald-700">
                {analyticsAgg?.ga4.active_users !== null && analyticsAgg?.ga4.active_users !== undefined
                  ? analyticsAgg.ga4.active_users.toLocaleString()
                  : '—'}
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-slate-500">
                GA4 Users ({analyticsAgg?.ga4.included_websites ?? 0}/{analyticsAgg?.total_websites ?? 35})
              </p>
              <p className="mt-1 text-lg font-bold text-[#212121]">
                {analyticsAgg?.ga4.total_users !== null && analyticsAgg?.ga4.total_users !== undefined
                  ? analyticsAgg.ga4.total_users.toLocaleString()
                  : '—'}
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-slate-500">
                GA4 Sessions ({analyticsAgg?.ga4.included_websites ?? 0}/{analyticsAgg?.total_websites ?? 35})
              </p>
              <p className="mt-1 text-lg font-bold text-[#212121]">
                {analyticsAgg?.ga4.sessions !== null && analyticsAgg?.ga4.sessions !== undefined
                  ? analyticsAgg.ga4.sessions.toLocaleString()
                  : '—'}
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-slate-500">
                GSC Clicks ({analyticsAgg?.gsc.included_websites ?? 0}/{analyticsAgg?.total_websites ?? 35})
              </p>
              <p className="mt-1 text-lg font-bold text-[#212121]">
                {analyticsAgg?.gsc.clicks !== null && analyticsAgg?.gsc.clicks !== undefined
                  ? analyticsAgg.gsc.clicks.toLocaleString()
                  : '—'}
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-slate-500">
                GSC Impressions ({analyticsAgg?.gsc.included_websites ?? 0}/{analyticsAgg?.total_websites ?? 35})
              </p>
              <p className="mt-1 text-lg font-bold text-[#212121]">
                {analyticsAgg?.gsc.impressions !== null && analyticsAgg?.gsc.impressions !== undefined
                  ? analyticsAgg.gsc.impressions.toLocaleString()
                  : '—'}
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-slate-500">GTM Containers</p>
              <p className="mt-1 text-lg font-bold text-[#212121]">
                {analyticsAgg ? `${analyticsAgg.gtm.connected_websites} (${analyticsAgg.gtm.published_containers} live)` : '—'}
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-slate-500">Clarity Connected</p>
              <p className="mt-1 text-lg font-bold text-[#212121]">
                {analyticsAgg ? `${analyticsAgg.clarity.connected_websites}/${analyticsAgg.total_websites}` : '—'}
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Visitor Overview & Lead Generation Overview */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-[#212121]">Visitor &amp; Page View Overview</h2>
              <p className="text-xs text-slate-500">
                {backendConnected
                  ? 'Custom Website Tracker events stored in PostgreSQL (separate from GA4)'
                  : 'Sample preview trend (Django backend disconnected)'}
              </p>
            </div>
            <span className="rounded-full bg-blue-50 px-2.5 py-1 text-xs font-medium text-[#2563eb]">
              {backendConnected ? 'Custom Tracker' : 'Demo Trend'}
            </span>
          </div>
          <div
            className="h-64 w-full"
            style={
              visitorChartData.length > 0
                ? { maxWidth: `${Math.max(320, visitorChartData.length * 120)}px` }
                : undefined
            }
          >
            {visitorChartData.length === 0 ? (
              <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-200 text-xs text-slate-500">
                No visitor trend data recorded yet for this date range.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={visitorChartData}
                  margin={{ top: 10, right: 12, left: 0, bottom: 0 }}
                  barCategoryGap="15%"
                  barGap={4}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} />
                  <Tooltip cursor={{ fill: 'rgba(37, 99, 235, 0.06)', stroke: 'none', strokeWidth: 0 }} />
                  <Bar
                    dataKey="pageViews"
                    name={summary?.daily_trend?.length ? 'Page Views' : 'GA4 Page Views'}
                    fill="#2563eb"
                    radius={[4, 4, 0, 0]}
                    maxBarSize={28}
                  />
                  <Bar
                    dataKey="visitors"
                    name={summary?.daily_trend?.length ? 'Visitors' : 'GA4 Users'}
                    fill="#93c5fd"
                    radius={[4, 4, 0, 0]}
                    maxBarSize={28}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* Website Status Overview */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="text-base font-semibold text-[#212121]">Website Status Overview</h2>
          <p className="mb-4 text-xs text-slate-500">Current uptime distribution</p>
          <div className="h-48 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={statusChartData}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={50}
                  outerRadius={75}
                  paddingAngle={4}
                >
                  {statusChartData.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 grid grid-cols-3 gap-2 text-center text-xs">
            {statusChartData.map((item) => (
              <div key={item.name} className="rounded-lg bg-slate-50 p-2">
                <div className="font-semibold text-[#212121]">{item.value}</div>
                <div className="text-slate-500">{item.name}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Lead Generation Overview & Website Performance */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4">
            <h2 className="text-base font-semibold text-[#212121]">Lead Generation Overview</h2>
            <p className="text-xs text-slate-500">
              Confirmed form leads vs intent clicks (Phone, WhatsApp, Email)
            </p>
          </div>
          <div className="h-60 w-full">
            {leadChartData.length === 0 ? (
              <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-200 text-xs text-slate-500">
                No confirmed leads or intent clicks recorded yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={leadChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} />
                  <Tooltip cursor={{ fill: 'rgba(37, 99, 235, 0.06)', stroke: 'none', strokeWidth: 0 }} />
                  <Bar dataKey="confirmedLeads" name="Confirmed Leads" fill="#2563eb" barSize={75} activeBar={{ stroke: 'none', strokeWidth: 0, fillOpacity: 0.88 }} radius={[6, 6, 0, 0]} />
                  <Bar dataKey="intentClicks" name="Intent Clicks" fill="#93c5fd" barSize={75} activeBar={{ stroke: 'none', strokeWidth: 0, fillOpacity: 0.88 }} radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4">
            <h2 className="text-base font-semibold text-[#212121]">Website Performance</h2>
            <p className="text-xs text-slate-500">Response time in milliseconds (ms)</p>
          </div>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={performanceData} margin={{ top: 10, right: 12, left: 0, bottom: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis
                  dataKey="name"
                  interval={0}
                  height={60}
                  tick={(props: { x?: number | string; y?: number | string; payload?: { value?: string } }) => {
                    const x = Number(props.x ?? 0);
                    const y = Number(props.y ?? 0);
                    const full = String(props.payload?.value ?? '');
                    const label = full.length > 16 ? `${full.slice(0, 14)}…` : full;
                    return (
                      <g transform={`translate(${x},${y})`}>
                        <title>{`https://${full}`}</title>
                        <text
                          x={0}
                          y={0}
                          dy={12}
                          textAnchor="end"
                          fill="#64748b"
                          fontSize={11}
                          transform="rotate(-28)"
                        >
                          {label}
                        </text>
                      </g>
                    );
                  }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} />
                <Tooltip
                  cursor={{ fill: 'rgba(37, 99, 235, 0.06)', stroke: 'none', strokeWidth: 0 }}
                  content={({ active, payload }) => {
                    if (!active || !payload || !payload.length) return null;
                    const item = payload[0]?.payload as { name?: string; url?: string; ms?: number } | undefined;
                    if (!item) return null;
                    return (
                      <div className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs shadow-md">
                        <div className="font-semibold text-[#212121]">{item.name}</div>
                        <div className="text-[11px] text-[#2563eb]">{item.url}</div>
                        <div className="mt-1 text-slate-600">
                          Response: <span className="font-semibold text-[#0a1630]">{item.ms} ms</span>
                        </div>
                      </div>
                    );
                  }}
                />
                <Bar dataKey="ms" name="Response (ms)" fill="#0a1630" maxBarSize={56} activeBar={{ stroke: 'none', strokeWidth: 0, fillOpacity: 0.88 }} radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Top Websites by Visitors, Top Websites by Leads, Recent Activity */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#212121]">Top Websites by Visitors</h2>
            <Link
              to="/website-traker/websites"
              className="inline-flex items-center gap-1 text-xs font-medium text-[#2563eb] hover:underline"
            >
              View All <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="space-y-3">
            {topByVisitors.map((site, idx) => (
              <Link
                key={site.id}
                to={`/website-traker/websites/${site.id}`}
                className="flex items-center justify-between rounded-xl border border-slate-100 px-3 py-2.5 transition hover:border-[#2563eb]/40 hover:bg-blue-50/40"
              >
                <div className="text-sm font-medium text-[#212121]">
                  {idx + 1}. {site.domain}
                </div>
                <div className="text-sm font-semibold text-[#2563eb]">
                  {site.visitors.toLocaleString()}
                </div>
              </Link>
            ))}
            {topByVisitors.length === 0 && (
              <p className="py-6 text-center text-xs text-slate-400">No visitor data recorded yet.</p>
            )}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#212121]">Top Websites by Leads</h2>
            <Link
              to="/website-traker/reports"
              className="inline-flex items-center gap-1 text-xs font-medium text-[#2563eb] hover:underline"
            >
              Reports <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="space-y-3">
            {topByLeads.map((site, idx) => (
              <Link
                key={site.id}
                to={`/website-traker/websites/${site.id}`}
                className="flex items-center justify-between rounded-xl border border-slate-100 px-3 py-2.5 transition hover:border-[#2563eb]/40 hover:bg-blue-50/40"
              >
                <div className="text-sm font-medium text-[#212121]">
                  {idx + 1}. {site.domain}
                </div>
                <div className="text-sm font-semibold text-emerald-600">
                  {site.leads} {site.leads === 1 ? 'lead' : 'leads'}
                </div>
              </Link>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#212121]">Recent Website Activity</h2>
            <Link
              to="/website-traker/activity"
              className="inline-flex items-center gap-1 text-xs font-medium text-[#2563eb] hover:underline"
            >
              View All <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="space-y-3">
            {activityLogs.slice(0, 5).map((log) => (
              <div key={log.id} className="rounded-xl border border-slate-100 p-2.5 text-xs">
                <div className="flex items-center justify-between font-semibold text-[#212121]">
                  <span>{log.website_name}</span>
                  <span className="text-[11px] font-normal text-slate-400">{log.created_at}</span>
                </div>
                <p className="mt-0.5 text-slate-600">{log.action}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
