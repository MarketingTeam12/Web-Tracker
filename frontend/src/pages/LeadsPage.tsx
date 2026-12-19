import { useEffect, useState } from 'react';
import { Download, Mail, RefreshCw } from 'lucide-react';
import { apiClient } from '../api/client';
import { useRealtime } from '../context/RealtimeContext';

interface CrmLead {
  id: number;
  website_id: number;
  website_name: string;
  domain: string;
  name: string;
  email: string;
  phone: string;
  form_type: string;
  landing_page: string;
  source: string;
  medium: string;
  status: 'New' | 'Contacted' | 'Follow-up' | 'Qualified' | 'Converted' | 'Lost';
  notes: string;
  created_at: string;
}

interface EmailLog {
  id: number;
  lead_id: number;
  domain: string;
  recipient: string;
  subject: string;
  status: 'Pending' | 'Sent' | 'Failed';
  attempts: number;
  error_message: string;
  sent_at: string | null;
  created_at: string;
}

export function LeadsPage() {
  const { notifications } = useRealtime();
  const [tab, setTab] = useState<'leads' | 'emails'>('leads');
  const [leads, setLeads] = useState<CrmLead[]>([]);
  const [emailLogs, setEmailLogs] = useState<EmailLog[]>([]);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');

  const loadData = async () => {
    try {
      const [lRes, eRes] = await Promise.all([
        apiClient.get<CrmLead[]>('/crm-leads/'),
        apiClient.get<EmailLog[]>('/email-logs/'),
      ]);
      setLeads(lRes.data);
      setEmailLogs(eRes.data);
    } catch {
      // ignore if offline
    }
  };

  useEffect(() => {
    loadData();
  }, [notifications.length]);

  const filtered = leads.filter((l) => {
    const matchesStatus = statusFilter === 'All' || l.status === statusFilter;
    const q = search.trim().toLowerCase();
    const matchesQ =
      !q ||
      l.domain.toLowerCase().includes(q) ||
      l.name.toLowerCase().includes(q) ||
      l.email.toLowerCase().includes(q) ||
      l.phone.toLowerCase().includes(q);
    return matchesStatus && matchesQ;
  });

  const updateLeadStatus = async (id: number, status: CrmLead['status']) => {
    setLeads((prev) => prev.map((l) => (l.id === id ? { ...l, status } : l)));
    await apiClient.patch(`/crm-leads/${id}/`, { status });
  };

  const exportCsv = () => {
    const headers = ['ID', 'Domain', 'Form Type', 'Name', 'Email', 'Phone', 'Status', 'Landing Page', 'Source', 'Created At'];
    const rows = filtered.map((l) => [
      l.id,
      l.domain,
      l.form_type,
      l.name,
      l.email,
      l.phone,
      l.status,
      l.landing_page,
      `${l.source}/${l.medium}`,
      l.created_at,
    ]);
    const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'website-traker-leads.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-[#212121]">Leads & Email Alerts</h1>
          <p className="text-sm text-slate-500">
            Confirmed form submissions across all connected websites + email delivery logs
          </p>
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={loadData}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold text-[#212121]"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button
            type="button"
            onClick={exportCsv}
            className="wt-gradient-btn inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold text-white"
          >
            <Download className="h-3.5 w-3.5" /> Export CSV
          </button>
        </div>
      </div>

      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => setTab('leads')}
          className={`rounded-xl px-4 py-2 text-xs font-semibold ${
            tab === 'leads' ? 'bg-[#2563eb] text-white' : 'bg-slate-100 text-slate-600'
          }`}
        >
          Confirmed Leads ({leads.length})
        </button>
        <button
          type="button"
          onClick={() => setTab('emails')}
          className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold ${
            tab === 'emails' ? 'bg-[#2563eb] text-white' : 'bg-slate-100 text-slate-600'
          }`}
        >
          <Mail className="h-3.5 w-3.5" /> Email Delivery Logs ({emailLogs.length})
        </button>
      </div>

      {tab === 'leads' ? (
        <>
          <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4">
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search name, email, phone, or domain..."
              className="w-full max-w-xs rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-[#2563eb] focus:outline-none"
            />
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
            >
              <option value="All">All Statuses</option>
              <option value="New">New</option>
              <option value="Contacted">Contacted</option>
              <option value="Follow-up">Follow-up</option>
              <option value="Qualified">Qualified</option>
              <option value="Converted">Converted</option>
              <option value="Lost">Lost</option>
            </select>
          </div>

          <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Website</th>
                    <th className="px-4 py-3">Form Type</th>
                    <th className="px-4 py-3">Visitor Contact</th>
                    <th className="px-4 py-3">Landing / Source</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Submitted</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.map((l) => (
                    <tr key={l.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3 font-medium text-[#212121]">{l.domain}</td>
                      <td className="px-4 py-3 text-xs">{l.form_type}</td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        <div className="font-semibold text-[#212121]">{l.name || '—'}</div>
                        <div>{l.email || '—'} • {l.phone || '—'}</div>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500">
                        <div>{l.landing_page}</div>
                        <div>{l.source} / {l.medium}</div>
                      </td>
                      <td className="px-4 py-3">
                        <select
                          value={l.status}
                          onChange={(e) => updateLeadStatus(l.id, e.target.value as CrmLead['status'])}
                          className="rounded-lg border border-slate-200 px-2 py-1 text-xs font-semibold"
                        >
                          <option value="New">New</option>
                          <option value="Contacted">Contacted</option>
                          <option value="Follow-up">Follow-up</option>
                          <option value="Qualified">Qualified</option>
                          <option value="Converted">Converted</option>
                          <option value="Lost">Lost</option>
                        </select>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500">
                        {new Date(l.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                  {filtered.length === 0 && (
                    <tr>
                      <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-500">
                        No confirmed leads yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-xs">
          <table className="w-full min-w-[780px] text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Lead</th>
                <th className="px-4 py-3">Recipient</th>
                <th className="px-4 py-3">Subject</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Attempts</th>
                <th className="px-4 py-3">Sent Time</th>
                <th className="px-4 py-3">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {emailLogs.map((log) => (
                <tr key={log.id}>
                  <td className="px-4 py-3 text-xs font-medium">#{log.lead_id} ({log.domain})</td>
                  <td className="px-4 py-3 text-xs">{log.recipient}</td>
                  <td className="px-4 py-3 text-xs">{log.subject}</td>
                  <td className="px-4 py-3">
                    <span
                      title={log.error_message || undefined}
                      className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        log.status === 'Sent'
                          ? 'bg-emerald-50 text-emerald-700'
                          : log.status === 'Failed'
                          ? 'bg-red-50 text-red-700'
                          : 'bg-amber-50 text-amber-700'
                      }`}
                    >
                      {log.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-xs">{log.attempts}</td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {log.sent_at ? new Date(log.sent_at).toLocaleString() : '—'}
                  </td>
                  <td className="px-4 py-3">
                    {log.status === 'Failed' ? (
                      <button
                        type="button"
                        onClick={() => apiClient.post(`/email-logs/${log.id}/retry/`).then(loadData)}
                        className="rounded-lg bg-blue-50 px-2.5 py-1 text-xs font-semibold text-[#2563eb] hover:bg-blue-100"
                      >
                        Retry
                      </button>
                    ) : log.status === 'Sent' ? (
                      <span className="text-xs font-medium text-emerald-700">Delivered</span>
                    ) : (
                      <span className="text-xs text-slate-500">Queued</span>
                    )}
                  </td>
                </tr>
              ))}
              {emailLogs.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-sm text-slate-500">
                    No email delivery logs yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
