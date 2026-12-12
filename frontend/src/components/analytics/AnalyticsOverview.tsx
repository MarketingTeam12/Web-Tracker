import { AlertTriangle, BarChart2, Clock, Flame, Globe, Tag } from 'lucide-react';
import type { AnalyticsOverviewData } from '../../api/analyticsApi';

export function AnalyticsOverview({ overview }: { overview: AnalyticsOverviewData | null }) {
  const cards = [
    { label: 'Total Websites', value: overview?.total_websites ?? 37, icon: Globe, tone: 'bg-blue-50 text-[#2563eb]' },
    { label: 'GA4 Connected', value: overview?.ga4_connected ?? 0, icon: BarChart2, tone: 'bg-emerald-50 text-emerald-600' },
    { label: 'GTM Connected', value: overview?.gtm_connected ?? 0, icon: Tag, tone: 'bg-sky-50 text-[#2563eb]' },
    { label: 'Clarity Connected', value: overview?.clarity_connected ?? 0, icon: Flame, tone: 'bg-indigo-50 text-indigo-600' },
    { label: 'Integration Errors', value: overview?.websites_with_errors ?? 0, icon: AlertTriangle, tone: 'bg-red-50 text-red-600' },
    {
      label: 'Last API Fetch',
      value: overview?.last_successful_fetch
        ? new Date(overview.last_successful_fetch).toLocaleTimeString()
        : 'Not fetched yet',
      icon: Clock,
      tone: 'bg-slate-100 text-[#0a1630]',
    },
  ];

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
      {cards.map((c) => {
        const Icon = c.icon;
        return (
          <div
            key={c.label}
            className="flex items-center justify-between rounded-2xl border border-slate-200 bg-white p-4 shadow-xs"
          >
            <div>
              <p className="text-xs font-medium text-slate-500">{c.label}</p>
              <p className="mt-1 text-lg font-bold text-[#212121]">{c.value}</p>
            </div>
            <div className={`flex h-10 w-10 items-center justify-center rounded-xl ${c.tone}`}>
              <Icon className="h-5 w-5" />
            </div>
          </div>
        );
      })}
    </div>
  );
}
