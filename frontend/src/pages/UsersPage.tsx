import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, RefreshCw, Search, Users } from 'lucide-react';
import { apiClient } from '../api/client';
import { useTracker } from '../context/TrackerContext';

interface WebsiteVisitorRow {
  id: number;
  session_id: string;
  visitor_token: string;
  website_id: number;
  website_name: string;
  domain: string;
  landing_page: string;
  current_page: string;
  source: string;
  medium: string;
  device_type: string;
  browser: string;
  os: string;
  country: string;
  status: 'Active' | 'Idle' | 'Offline' | string;
  first_seen: string;
  last_seen: string;
}

interface VisitorsResponse {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  visitors: WebsiteVisitorRow[];
}

const STATUS_BADGE: Record<string, string> = {
  Active: 'bg-emerald-50 text-emerald-700',
  Idle: 'bg-amber-50 text-amber-700',
  Offline: 'bg-slate-100 text-slate-600',
};

const PAGE_SIZE = 20;

export function UsersPage() {
  const { websites } = useTracker();
  const [visitors, setVisitors] = useState<WebsiteVisitorRow[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedWebsiteId, setSelectedWebsiteId] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('All');
  const [search, setSearch] = useState('');

  const fetchVisitors = async (targetPage = page) => {
    setLoading(true);
    setError('');
    try {
      const params: Record<string, string | number> = {
        page: targetPage,
        page_size: PAGE_SIZE,
      };
      if (selectedWebsiteId) params.website_id = selectedWebsiteId;
      if (statusFilter !== 'All') params.status = statusFilter;
      if (search.trim()) params.search = search.trim();
      const res = await apiClient.get<VisitorsResponse>('/visitors/', { params });
      setVisitors(res.data?.visitors ?? []);
      setTotal(res.data?.total ?? 0);
      setTotalPages(res.data?.total_pages ?? 1);
    } catch {
      setError('Unable to load website visitors from the backend.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchVisitors(page);
  }, [page, selectedWebsiteId, statusFilter, search]);

  const startIndex = total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const endIndex = Math.min(page * PAGE_SIZE, total);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#212121]">Website Visitors</h1>
          <p className="text-sm text-slate-500">
            Active and historical visitor sessions across your tracked websites
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-2 rounded-xl bg-blue-50 px-3.5 py-2 text-xs font-semibold text-[#2563eb]">
            <Users className="h-4 w-4" />
            {total} Total Visitors
          </div>
          <button
            type="button"
            onClick={() => fetchVisitors(page)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-[#212121] hover:bg-slate-50 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setPage(1);
              setSearch(e.target.value);
            }}
            placeholder="Search domain, page, browser, source, or session..."
            className="w-full rounded-xl border border-slate-200 bg-white py-2 pl-9 pr-3 text-sm text-[#212121] focus:border-[#2563eb] focus:outline-none"
          />
        </div>
        <select
          value={selectedWebsiteId}
          onChange={(e) => {
            setPage(1);
            setSelectedWebsiteId(e.target.value);
          }}
          className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-[#212121] focus:border-[#2563eb] focus:outline-none"
        >
          <option value="">All Websites</option>
          {websites.map((w) => (
            <option key={w.id} value={String(w.id)}>
              {w.domain}
            </option>
          ))}
        </select>
        <div className="flex gap-1.5">
          {['All', 'Active', 'Idle', 'Offline'].map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => {
                setPage(1);
                setStatusFilter(st);
              }}
              className={`rounded-xl px-3 py-2 text-xs font-semibold transition ${
                statusFilter === st
                  ? 'bg-[#2563eb] text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {st === 'Offline' ? 'Exited' : st}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-xs">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Visitor ID</th>
              <th className="px-4 py-3">Website</th>
              <th className="px-4 py-3">Page</th>
              <th className="px-4 py-3">Device / Browser</th>
              <th className="px-4 py-3">Source</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Last Seen</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-sm text-slate-500">
                  Loading website visitors...
                </td>
              </tr>
            ) : visitors.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-8 text-center text-sm text-slate-500">
                  No website visitors found for the selected filter.
                </td>
              </tr>
            ) : (
              visitors.map((v) => (
                <tr key={v.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-mono text-xs text-slate-700">
                    {v.session_id.slice(0, 12)}
                  </td>
                  <td className="px-4 py-3 font-medium text-[#212121]">{v.domain}</td>
                  <td className="px-4 py-3 text-slate-600 max-w-[220px] truncate" title={v.current_page}>
                    {v.current_page}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {v.device_type} • {v.browser} ({v.os})
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {v.source} / {v.medium}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        STATUS_BADGE[v.status] || 'bg-slate-100 text-slate-600'
                      }`}
                    >
                      {v.status === 'Offline' ? 'Exited' : v.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {new Date(v.last_seen).toLocaleString()}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-600">
        <div>
          Showing <span className="font-semibold text-[#212121]">{startIndex}</span>–
          <span className="font-semibold text-[#212121]">{endIndex}</span> of{' '}
          <span className="font-semibold text-[#212121]">{total}</span> visitors
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={page <= 1 || loading}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 font-semibold text-[#212121] hover:bg-slate-50 disabled:opacity-50"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Previous
          </button>
          <span className="px-2 font-medium text-[#0a1630]">
            Page {page} of {totalPages}
          </span>
          <button
            type="button"
            disabled={page >= totalPages || loading}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 font-semibold text-[#212121] hover:bg-slate-50 disabled:opacity-50"
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
