import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowUpDown,
  Eye,
  Plus,
  RefreshCw,
  Search,
  Trash2,
} from 'lucide-react';
import { analyticsApi, type AnalyticsDashboardAggregateResponse } from '../api/analyticsApi';
import { DemoBanner } from '../components/DemoBanner';
import { StatusBadge } from '../components/StatusBadge';
import { ConnectionsMappingPanel } from '../components/analytics/ConnectionsMappingPanel';
import { useTracker } from '../context/TrackerContext';
import type { Website, WebsiteStatus } from '../types/tracker';

type SortKey = 'name' | 'visitors' | 'leads' | 'status';

export function WebsitesPage() {
  const {
    websites,
    currentRole,
    globalSearch,
    setGlobalSearch,
    addWebsite,
    updateWebsite,
    deleteWebsite,
    checkAllWebsitesStatus,
  } = useTracker();

  const [checkingAll, setCheckingAll] = useState(false);
  const [viewMode, setViewMode] = useState<'list' | 'connections'>('list');
  const [ga4BySite, setGa4BySite] = useState<
    Record<number, { total_users: number | null; active_users: number | null; page_views: number | null }>
  >({});

  useEffect(() => {
    let active = true;
    analyticsApi
      .get<AnalyticsDashboardAggregateResponse>('/dashboard/', { params: { date_range: '30d' } })
      .then((res) => {
        if (!active) return;
        const map: Record<number, { total_users: number | null; active_users: number | null; page_views: number | null }> = {};
        for (const row of res.data.websites || []) {
          if (row.ga4) {
            map[row.website_id] = {
              total_users: row.ga4.total_users,
              active_users: row.ga4.active_users,
              page_views: row.ga4.page_views,
            };
          }
        }
        setGa4BySite(map);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const isDeveloper = currentRole === 'Developer';

  const [statusFilter, setStatusFilter] = useState<'All' | WebsiteStatus>('All');
  const [sortKey, setSortKey] = useState<SortKey>('name');
  const [sortAsc, setSortAsc] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 10;

  const [modalOpen, setModalOpen] = useState(false);
  const [editingSite, setEditingSite] = useState<Website | null>(null);
  const [formState, setFormState] = useState({ name: '', domain: '', url: '', language: 'English' });
  const [deleteTarget, setDeleteTarget] = useState<Website | null>(null);

  const filtered = useMemo(() => {
    const q = globalSearch.trim().toLowerCase();
    return websites
      .filter((w) => {
        const matchesSearch =
          !q || w.name.toLowerCase().includes(q) || w.domain.toLowerCase().includes(q);
        const matchesStatus = statusFilter === 'All' || w.status === statusFilter;
        return matchesSearch && matchesStatus;
      })
      .sort((a, b) => {
        let cmp = 0;
        if (sortKey === 'name') cmp = a.name.localeCompare(b.name);
        if (sortKey === 'visitors') cmp = a.visitors - b.visitors;
        if (sortKey === 'leads') cmp = a.leads - b.leads;
        if (sortKey === 'status') cmp = a.status.localeCompare(b.status);
        return sortAsc ? cmp : -cmp;
      });
  }, [websites, globalSearch, statusFilter, sortKey, sortAsc]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const currentPage = Math.min(page, totalPages);
  const paginated = filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) setSortAsc(!sortAsc);
    else {
      setSortKey(key);
      setSortAsc(true);
    }
  };

  const openAddModal = () => {
    setEditingSite(null);
    setFormState({ name: '', domain: '', url: '', language: 'English' });
    setModalOpen(true);
  };

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (!formState.name.trim() || !formState.domain.trim()) return;
    if (editingSite) {
      updateWebsite(editingSite.id, formState);
    } else {
      addWebsite(formState);
    }
    setModalOpen(false);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-[#212121]">All Websites</h1>
          <p className="text-sm text-slate-500">
            Manage and monitor all {websites.length} tracked websites
          </p>
        </div>

        {isDeveloper && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={checkingAll}
              onClick={async () => {
                setCheckingAll(true);
                await checkAllWebsitesStatus();
                setCheckingAll(false);
              }}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-[#212121] shadow-xs transition hover:border-[#2563eb] hover:text-[#2563eb] disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${checkingAll ? 'animate-spin text-[#2563eb]' : ''}`} />
              {checkingAll ? 'Checking All...' : 'Check All'}
            </button>
            <button
              type="button"
              onClick={openAddModal}
              className="wt-gradient-btn inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition"
            >
              <Plus className="h-4 w-4" />
              Add Website
            </button>
          </div>
        )}
      </div>

      <DemoBanner />

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        <button
          type="button"
          onClick={() => setViewMode('list')}
          className={`rounded-xl px-4 py-2 text-xs font-semibold transition ${
            viewMode === 'list'
              ? 'bg-[#2563eb] text-white'
              : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
          }`}
        >
          Websites & Uptime ({websites.length})
        </button>
        <button
          type="button"
          onClick={() => setViewMode('connections')}
          className={`rounded-xl px-4 py-2 text-xs font-semibold transition ${
            viewMode === 'connections'
              ? 'bg-[#2563eb] text-white'
              : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
          }`}
        >
          Google & Clarity Connections
        </button>
      </div>

      {viewMode === 'connections' ? (
        <ConnectionsMappingPanel />
      ) : (
        <>

      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={globalSearch}
            onChange={(e) => {
              setGlobalSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Filter by name or domain..."
            className="w-full rounded-xl border border-slate-200 py-2 pl-9 pr-3 text-sm focus:border-[#2563eb] focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(['All', 'Live', 'Down', 'Unknown'] as const).map((status) => (
            <button
              key={status}
              type="button"
              onClick={() => {
                setStatusFilter(status);
                setPage(1);
              }}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                statusFilter === status
                  ? 'bg-[#2563eb] text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {status}
            </button>
          ))}
        </div>
      </div>

      {/* Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1160px] table-fixed text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
              <tr>
                <th className="w-16 px-4 py-3">S.No</th>
                <th className="w-52 px-4 py-3">
                  <button
                    type="button"
                    onClick={() => toggleSort('name')}
                    className="inline-flex items-center gap-1 whitespace-nowrap hover:text-[#2563eb]"
                  >
                    Website Name <ArrowUpDown className="h-3 w-3 shrink-0" />
                  </button>
                </th>
                <th className="w-44 px-4 py-3">Domain</th>
                <th className="w-28 px-4 py-3">
                  <button
                    type="button"
                    onClick={() => toggleSort('status')}
                    className="inline-flex items-center gap-1 whitespace-nowrap hover:text-[#2563eb]"
                  >
                    Status <ArrowUpDown className="h-3 w-3 shrink-0" />
                  </button>
                </th>
                <th className="w-28 px-4 py-3">
                  <button
                    type="button"
                    onClick={() => toggleSort('visitors')}
                    className="inline-flex items-center gap-1 whitespace-nowrap hover:text-[#2563eb]"
                  >
                    Visitors <ArrowUpDown className="h-3 w-3 shrink-0" />
                  </button>
                </th>
                <th className="w-24 px-4 py-3 whitespace-nowrap">Live Users</th>
                <th className="w-28 px-4 py-3 whitespace-nowrap">Page Views</th>
                <th className="w-28 px-4 py-3 whitespace-nowrap">Button Clicks</th>
                <th className="w-24 px-4 py-3">
                  <button
                    type="button"
                    onClick={() => toggleSort('leads')}
                    className="inline-flex items-center gap-1 whitespace-nowrap hover:text-[#2563eb]"
                  >
                    Leads <ArrowUpDown className="h-3 w-3 shrink-0" />
                  </button>
                </th>
                <th className="w-36 px-4 py-3 whitespace-nowrap">Last Checked</th>
                <th className="w-36 px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {paginated.map((site, idx) => (
                <tr key={site.id} className="transition hover:bg-blue-50/30">
                  <td className="px-4 py-3 text-slate-500">
                    {(currentPage - 1) * pageSize + idx + 1}
                  </td>
                  <td className="px-4 py-3 font-medium text-[#212121]">
                    <Link
                      to={`/website-traker/websites/${site.id}`}
                      className="hover:text-[#2563eb] hover:underline"
                    >
                      {site.name}
                    </Link>
                    <div className="text-[11px] font-normal text-slate-400">
                      Language: {site.language}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <a
                      href={site.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-xs font-medium text-[#2563eb] hover:underline"
                    >
                      {site.domain}
                    </a>
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={site.status} />
                  </td>
                  <td className="px-4 py-3 font-medium">
                    {(site.visitors > 0 ? site.visitors : ga4BySite[site.id]?.total_users ?? 0).toLocaleString()}
                  </td>
                  <td className="px-4 py-3">
                    {site.live_users > 0 ? (
                      <span className="font-semibold text-emerald-700">{site.live_users}</span>
                    ) : ga4BySite[site.id]?.active_users !== null &&
                      ga4BySite[site.id]?.active_users !== undefined ? (
                      <span className="font-semibold text-[#2563eb]" title="GA4 Realtime Active Users">
                        {ga4BySite[site.id].active_users}
                      </span>
                    ) : (
                      0
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {(site.page_views > 0 ? site.page_views : ga4BySite[site.id]?.page_views ?? 0).toLocaleString()}
                  </td>
                  <td className="px-4 py-3">{site.button_clicks.toLocaleString()}</td>
                  <td className="px-4 py-3 font-semibold text-emerald-700">{site.leads}</td>
                  <td className="px-4 py-3 text-xs text-slate-500">{site.last_checked}</td>
                  <td className="px-4 py-3">
                    <div className="flex items-center justify-end gap-1.5">
                      <Link
                        to={`/website-traker/websites/${site.id}`}
                        className="rounded-lg p-1.5 text-[#2563eb] hover:bg-blue-50"
                        title="View details"
                      >
                        <Eye className="h-4 w-4" />
                      </Link>
                      {isDeveloper && (
                        <button
                          type="button"
                          onClick={() => setDeleteTarget(site)}
                          className="rounded-lg p-1.5 text-red-600 hover:bg-red-50"
                          title="Delete website"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {paginated.length === 0 && (
                <tr>
                  <td colSpan={11} className="px-4 py-10 text-center text-sm text-slate-500">
                    No websites match your current filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-4 py-3 text-xs text-slate-500">
          <div>
            Showing {filtered.length === 0 ? 0 : (currentPage - 1) * pageSize + 1} to{' '}
            {Math.min(currentPage * pageSize, filtered.length)} of {filtered.length} websites
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={currentPage === 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="rounded-lg border border-slate-200 px-2.5 py-1 font-medium disabled:opacity-40"
            >
              Prev
            </button>
            {Array.from({ length: totalPages }, (_, i) => i + 1).map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setPage(p)}
                className={`rounded-lg px-2.5 py-1 font-semibold ${
                  p === currentPage
                    ? 'bg-[#2563eb] text-white'
                    : 'border border-slate-200 text-slate-600 hover:bg-slate-50'
                }`}
              >
                {p}
              </button>
            ))}
            <button
              type="button"
              disabled={currentPage === totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="rounded-lg border border-slate-200 px-2.5 py-1 font-medium disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>

      {/* Add / Edit Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h2 className="text-lg font-bold text-[#212121]">
              {editingSite ? 'Edit Website' : 'Add Website'}
            </h2>
            <form onSubmit={handleSave} className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">Website Name</label>
                <input
                  required
                  value={formState.name}
                  onChange={(e) => setFormState({ ...formState, name: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-[#2563eb] focus:outline-none"
                  placeholder="e.g. Hanioo (IN)"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">Domain</label>
                <input
                  required
                  value={formState.domain}
                  onChange={(e) => setFormState({ ...formState, domain: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-[#2563eb] focus:outline-none"
                  placeholder="e.g. hanioo.in"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">URL</label>
                <input
                  value={formState.url}
                  onChange={(e) => setFormState({ ...formState, url: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-[#2563eb] focus:outline-none"
                  placeholder="https://hanioo.in"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">Language</label>
                <input
                  value={formState.language}
                  onChange={(e) => setFormState({ ...formState, language: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-[#2563eb] focus:outline-none"
                  placeholder="English"
                />
              </div>
              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-600"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="wt-gradient-btn rounded-xl px-4 py-2 text-sm font-semibold text-white"
                >
                  {editingSite ? 'Save Changes' : 'Create Website'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {deleteTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl">
            <h2 className="text-lg font-bold text-[#212121]">Delete Website?</h2>
            <p className="mt-2 text-sm text-slate-600">
              Are you sure you want to remove <strong>{deleteTarget.domain}</strong> from Website
              Traker?
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-600"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  deleteWebsite(deleteTarget.id);
                  setDeleteTarget(null);
                }}
                className="rounded-xl bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700"
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
        </>
      )}
    </div>
  );
}
