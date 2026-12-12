import { useMemo, useState } from 'react';
import { ArrowUpDown, Eye, Flame, RefreshCw, Search } from 'lucide-react';
import type { AnalyticsWebsiteRow } from '../../api/analyticsApi';
import { IntegrationStatus } from './IntegrationStatus';

interface Props {
  websites: AnalyticsWebsiteRow[];
  refreshingAll: boolean;
  refreshingId: number | null;
  onSelectWebsite: (id: number) => void;
  onRefreshSite: (id: number) => void;
  onRefreshAll: () => void;
}

export function AnalyticsWebsiteTable({
  websites,
  refreshingAll,
  refreshingId,
  onSelectWebsite,
  onRefreshSite,
  onRefreshAll,
}: Props) {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'All' | 'Connected' | 'Error' | 'Not Configured'>('All');
  const [sortAsc, setSortAsc] = useState(false);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return websites
      .filter((w) => {
        const matchesQ =
          !q || w.website_name.toLowerCase().includes(q) || w.domain.toLowerCase().includes(q);
        const statuses = [w.ga4_status, w.gtm_status, w.clarity_status];
        const matchesStatus =
          statusFilter === 'All' ||
          (statusFilter === 'Connected' && statuses.includes('Connected')) ||
          (statusFilter === 'Error' && statuses.includes('Error')) ||
          (statusFilter === 'Not Configured' && statuses.every((s) => s === 'Not Configured' || s === 'Disabled'));
        return matchesQ && matchesStatus;
      })
      .sort((a, b) => {
        const av = a.visitors ?? -1;
        const bv = b.visitors ?? -1;
        return sortAsc ? av - bv : bv - av;
      });
  }, [websites, search, statusFilter, sortAsc]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search name or domain..."
              className="w-full rounded-xl border border-slate-200 py-2 pl-9 pr-3 text-xs focus:border-[#2563eb] focus:outline-none"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
            className="rounded-xl border border-slate-200 px-3 py-2 text-xs font-medium"
          >
            <option value="All">All Statuses</option>
            <option value="Connected">Connected</option>
            <option value="Error">With Errors</option>
            <option value="Not Configured">Not Configured</option>
          </select>
        </div>

        <button
          type="button"
          disabled={refreshingAll}
          onClick={onRefreshAll}
          className="wt-gradient-btn inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${refreshingAll ? 'animate-spin' : ''}`} />
          {refreshingAll ? 'Refreshing All 37...' : 'Refresh All Websites'}
        </button>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1220px] table-fixed text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
              <tr>
                <th className="w-44 px-3 py-3">Website Name</th>
                <th className="w-40 px-3 py-3">Domain</th>
                <th className="w-28 px-3 py-3">GA4 Status</th>
                <th className="w-28 px-3 py-3">GTM Status</th>
                <th className="w-28 px-3 py-3">Clarity Status</th>
                <th className="w-24 px-3 py-3">
                  <button
                    type="button"
                    onClick={() => setSortAsc(!sortAsc)}
                    className="inline-flex items-center gap-1 hover:text-[#2563eb]"
                  >
                    Visitors <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="w-24 px-3 py-3">Active Users</th>
                <th className="w-20 px-3 py-3">Sessions</th>
                <th className="w-24 px-3 py-3">Organic</th>
                <th className="w-24 px-3 py-3">Heatmap</th>
                <th className="w-32 px-3 py-3">Last Synced</th>
                <th className="w-24 px-3 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((row) => (
                <tr key={row.website_id} className="hover:bg-blue-50/30">
                  <td className="truncate px-3 py-3 font-medium text-[#212121]">{row.website_name}</td>
                  <td className="truncate px-3 py-3 text-[#2563eb]">{row.domain}</td>
                  <td className="px-3 py-3"><IntegrationStatus status={row.ga4_status} /></td>
                  <td className="px-3 py-3"><IntegrationStatus status={row.gtm_status} /></td>
                  <td className="px-3 py-3"><IntegrationStatus status={row.clarity_status} /></td>
                  <td className="px-3 py-3 font-medium">{row.visitors !== null ? row.visitors.toLocaleString() : '—'}</td>
                  <td className="px-3 py-3">{row.active_users !== null ? row.active_users.toLocaleString() : '—'}</td>
                  <td className="px-3 py-3">{row.sessions !== null ? row.sessions.toLocaleString() : '—'}</td>
                  <td className="px-3 py-3">{row.organic_traffic !== null ? row.organic_traffic.toLocaleString() : '—'}</td>
                  <td className="px-3 py-3">
                    {row.heatmaps?.configured && row.heatmaps.links.click_heatmap ? (
                      <a
                        href={row.heatmaps.links.click_heatmap}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 font-semibold text-[#2563eb] hover:underline"
                      >
                        <Flame className="h-3.5 w-3.5" /> Open
                      </a>
                    ) : (
                      <span className="text-slate-400">N/A</span>
                    )}
                  </td>
                  <td className="truncate px-3 py-3 text-slate-500">
                    {row.last_synced ? new Date(row.last_synced).toLocaleTimeString() : '—'}
                  </td>
                  <td className="px-3 py-3 text-right">
                    <div className="flex justify-end gap-1">
                      <button
                        type="button"
                        onClick={() => onSelectWebsite(row.website_id)}
                        className="rounded-lg p-1.5 text-[#2563eb] hover:bg-blue-50"
                        title="View analytics details"
                      >
                        <Eye className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        disabled={refreshingId === row.website_id}
                        onClick={() => onRefreshSite(row.website_id)}
                        className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100"
                        title="Refresh site data"
                      >
                        <RefreshCw className={`h-4 w-4 ${refreshingId === row.website_id ? 'animate-spin text-[#2563eb]' : ''}`} />
                      </button>
                    </div>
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
