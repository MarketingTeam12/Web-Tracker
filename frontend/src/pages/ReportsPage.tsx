import { useEffect, useState } from 'react';
import { Download } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { analyticsApi, type AnalyticsDashboardAggregateResponse } from '../api/analyticsApi';
import { DateFilterBar } from '../components/DateFilterBar';
import { DemoBanner } from '../components/DemoBanner';
import { StatusBadge } from '../components/StatusBadge';
import { useTracker } from '../context/TrackerContext';

type ReportTab = 'ga4_users' | 'gsc_clicks' | 'visitors' | 'page_views' | 'leads' | 'uptime' | 'performance';

const REPORT_TABS: { key: ReportTab; label: string }[] = [
  { key: 'ga4_users', label: 'GA4 Users' },
  { key: 'gsc_clicks', label: 'Search Console' },
  { key: 'visitors', label: 'Tracker Visitors' },
  { key: 'page_views', label: 'Tracker Page Views' },
  { key: 'leads', label: 'Lead Comparison' },
  { key: 'uptime', label: 'Live & Down' },
  { key: 'performance', label: 'Performance' },
];

function csvCell(val: string | number | null | undefined): string {
  if (val === null || val === undefined) return 'N/A';
  const s = String(val);
  if (s.includes(',') || s.includes('"') || s.includes('\n')) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

export function ReportsPage() {
  const { websites, dateRange, customStartDate, customEndDate } = useTracker();
  const [activeTab, setActiveTab] = useState<ReportTab>('ga4_users');
  const [analyticsAgg, setAnalyticsAgg] = useState<AnalyticsDashboardAggregateResponse | null>(null);
  const [loadingAgg, setLoadingAgg] = useState(true);

  useEffect(() => {
    let active = true;
    setLoadingAgg(true);
    analyticsApi
      .get<AnalyticsDashboardAggregateResponse>('/dashboard/', {
        params: {
          date_range: dateRange,
          ...(dateRange === 'custom' ? { start_date: customStartDate, end_date: customEndDate } : {}),
        },
      })
      .then((res) => {
        if (active) setAnalyticsAgg(res.data);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLoadingAgg(false);
      });
    return () => {
      active = false;
    };
  }, [dateRange, customStartDate, customEndDate]);

  const snapByWebsiteId = new Map(
    (analyticsAgg?.websites ?? []).map((item) => [item.website_id, item])
  );

  const mergedRows = websites.map((w) => {
    const snap = snapByWebsiteId.get(w.id);
    return {
      website: w,
      ga4Users: snap?.ga4?.total_users ?? null,
      ga4Sessions: snap?.ga4?.sessions ?? null,
      ga4Status: snap?.ga4_status ?? 'No Data',
      gscClicks: snap?.gsc?.clicks ?? null,
      gscImpressions: snap?.gsc?.impressions ?? null,
      gscStatus: snap?.gsc_status ?? 'No Data',
    };
  });

  const chartData = [...mergedRows]
    .filter((r) => {
      if (activeTab === 'ga4_users') return r.ga4Users !== null;
      if (activeTab === 'gsc_clicks') return r.gscClicks !== null;
      if (activeTab === 'performance') return r.website.response_time !== null;
      return true;
    })
    .sort((a, b) => {
      if (activeTab === 'ga4_users') return (b.ga4Users ?? -1) - (a.ga4Users ?? -1);
      if (activeTab === 'gsc_clicks') return (b.gscClicks ?? -1) - (a.gscClicks ?? -1);
      if (activeTab === 'leads') return b.website.leads - a.website.leads;
      if (activeTab === 'page_views') return b.website.page_views - a.website.page_views;
      if (activeTab === 'performance') return (b.website.response_time ?? 0) - (a.website.response_time ?? 0);
      return b.website.visitors - a.website.visitors;
    })
    .slice(0, 10)
    .map((r) => ({
      domain: r.website.domain,
      value:
        activeTab === 'ga4_users'
          ? r.ga4Users ?? 0
          : activeTab === 'gsc_clicks'
          ? r.gscClicks ?? 0
          : activeTab === 'leads'
          ? r.website.leads
          : activeTab === 'page_views'
          ? r.website.page_views
          : activeTab === 'performance'
          ? r.website.response_time ?? 0
          : r.website.visitors,
      intent: r.website.intent_clicks,
    }));

  const periodLabel = analyticsAgg?.date_range.label ?? dateRange;

  const exportCsv = () => {
    const headers = [
      'Website Name',
      'Domain',
      'Date Range',
      'Uptime Status',
      'GA4 Status',
      'GA4 Users',
      'GA4 Sessions',
      'GSC Status',
      'GSC Clicks',
      'GSC Impressions',
      'Tracker Visitors',
      'Tracker Page Views',
      'Tracker Button Clicks',
      'Confirmed Leads',
      'Response Time (ms)',
    ];
    const rows = mergedRows.map((r) => [
      csvCell(r.website.name),
      csvCell(r.website.domain),
      csvCell(periodLabel),
      csvCell(r.website.status),
      csvCell(r.ga4Status),
      csvCell(r.ga4Users),
      csvCell(r.ga4Sessions),
      csvCell(r.gscStatus),
      csvCell(r.gscClicks),
      csvCell(r.gscImpressions),
      csvCell(r.website.visitors),
      csvCell(r.website.page_views),
      csvCell(r.website.button_clicks),
      csvCell(r.website.leads),
      csvCell(r.website.response_time),
    ]);
    const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `website-traker-report-${activeTab}-${dateRange}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-[#212121]">Reports</h1>
          <p className="text-sm text-slate-500">
            Real PostgreSQL GA4, Search Console, uptime, and lead comparison ({periodLabel})
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <DateFilterBar />
          <button
            type="button"
            onClick={exportCsv}
            className="wt-gradient-btn inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold text-white"
          >
            <Download className="h-3.5 w-3.5" /> Export CSV
          </button>
        </div>
      </div>

      <DemoBanner />

      <div className="flex flex-wrap gap-2">
        {REPORT_TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setActiveTab(t.key)}
            className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
              activeTab === t.key
                ? 'bg-[#2563eb] text-white'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeTab !== 'uptime' && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="mb-4 text-base font-semibold text-[#212121]">
            Top 10 Websites — {REPORT_TABS.find((t) => t.key === activeTab)?.label}
          </h2>
          <div className="h-72 w-full">
            {loadingAgg && chartData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-slate-500">
                Loading PostgreSQL snapshot metrics...
              </div>
            ) : chartData.length === 0 ? (
              <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-200 text-xs text-slate-500">
                No connected snapshot data available for this metric yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 10, right: 16, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis
                    dataKey="domain"
                    interval={0}
                    tick={{ fontSize: 10, fill: '#64748b' }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} />
                  <Tooltip cursor={{ fill: 'rgba(37, 99, 235, 0.06)', stroke: 'none', strokeWidth: 0 }} />
                  <Bar
                    dataKey="value"
                    name={REPORT_TABS.find((t) => t.key === activeTab)?.label || 'Value'}
                    fill="#2563eb"
                    barSize={75}
                    activeBar={{ stroke: 'none', strokeWidth: 0, fillOpacity: 0.88 }}
                    radius={[6, 6, 0, 0]}
                  />
                  {activeTab === 'leads' && (
                    <Bar
                      dataKey="intent"
                      name="Lead-Intent Clicks"
                      fill="#93c5fd"
                      barSize={75}
                      activeBar={{ stroke: 'none', strokeWidth: 0, fillOpacity: 0.88 }}
                      radius={[6, 6, 0, 0]}
                    />
                  )}
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      )}

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Website</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">GA4 Users</th>
                <th className="px-4 py-3">GA4 Sessions</th>
                <th className="px-4 py-3">GSC Clicks</th>
                <th className="px-4 py-3">GSC Impressions</th>
                <th className="px-4 py-3">Confirmed Leads</th>
                <th className="px-4 py-3">Response Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {mergedRows.map((r) => (
                <tr key={r.website.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <div className="font-medium text-[#212121]">{r.website.name}</div>
                    <div className="text-xs text-slate-500">{r.website.domain}</div>
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={r.website.status} />
                  </td>
                  <td className="px-4 py-3">
                    {r.ga4Users !== null ? r.ga4Users.toLocaleString() : '—'}
                  </td>
                  <td className="px-4 py-3">
                    {r.ga4Sessions !== null ? r.ga4Sessions.toLocaleString() : '—'}
                  </td>
                  <td className="px-4 py-3">
                    {r.gscClicks !== null ? r.gscClicks.toLocaleString() : '—'}
                  </td>
                  <td className="px-4 py-3">
                    {r.gscImpressions !== null ? r.gscImpressions.toLocaleString() : '—'}
                  </td>
                  <td className="px-4 py-3 font-semibold text-emerald-700">{r.website.leads}</td>
                  <td className="px-4 py-3 text-slate-500">
                    {r.website.response_time ? `${r.website.response_time} ms` : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
