import { useState } from 'react';
import { Bell, CheckCheck } from 'lucide-react';
import { useRealtime } from '../context/RealtimeContext';

export function NotificationsPage() {
  const {
    notifications,
    unreadCount,
    browserNotifEnabled,
    requestBrowserNotif,
    markAsRead,
    markAllAsRead,
  } = useRealtime();

  const [search, setSearch] = useState('');
  const [eventFilter, setEventFilter] = useState('all');

  const filtered = notifications.filter((n) => {
    const matchesEvent = eventFilter === 'all' || n.event_type === eventFilter;
    const q = search.trim().toLowerCase();
    const matchesSearch =
      !q ||
      n.title.toLowerCase().includes(q) ||
      n.message.toLowerCase().includes(q) ||
      n.domain.toLowerCase().includes(q);
    return matchesEvent && matchesSearch;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-[#212121]">
            Sales Notifications {unreadCount > 0 && <span className="text-[#2563eb]">({unreadCount} unread)</span>}
          </h1>
          <p className="text-sm text-slate-500">
            Centralized real-time feed of visitors, leads, and chat alerts across all connected websites
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!browserNotifEnabled && (
            <button
              type="button"
              onClick={requestBrowserNotif}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-[#212121]"
            >
              <Bell className="h-4 w-4 text-[#2563eb]" /> Enable Desktop Alerts
            </button>
          )}
          <button
            type="button"
            onClick={markAllAsRead}
            className="wt-gradient-btn inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold text-white"
          >
            <CheckCheck className="h-4 w-4" /> Mark All Read
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4">
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search notifications..."
          className="w-full max-w-xs rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-[#2563eb] focus:outline-none"
        />
        <select
          value={eventFilter}
          onChange={(e) => setEventFilter(e.target.value)}
          className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
        >
          <option value="all">All Event Types</option>
          <option value="visitor_opened">New Visitor</option>
          <option value="form_submit">Confirmed Lead</option>
          <option value="whatsapp_click">WhatsApp Click</option>
          <option value="phone_click">Phone Click</option>
          <option value="chat_message">Chat Message</option>
        </select>
      </div>

      <div className="space-y-3">
        {filtered.map((n) => (
          <div
            key={n.id}
            onClick={() => !n.is_read && markAsRead(n.id)}
            className={`cursor-pointer rounded-2xl border p-4 transition ${
              n.is_read
                ? 'border-slate-200 bg-white'
                : 'border-[#2563eb]/40 bg-blue-50/40 shadow-xs'
            }`}
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  {!n.is_read && <span className="h-2 w-2 rounded-full bg-[#2563eb]" />}
                  <span className="text-sm font-semibold text-[#212121]">{n.title}</span>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                    {n.event_type}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-600">{n.message}</p>
                <div className="mt-1.5 flex flex-wrap gap-3 text-[11px] text-slate-400">
                  <span>{n.domain}</span>
                  <span>Page: {n.page_url || '/'}</span>
                  {n.visitor_source && <span>Source: {n.visitor_source}</span>}
                </div>
              </div>
              <div className="text-right text-[11px] text-slate-400">
                {new Date(n.created_at).toLocaleString()}
              </div>
            </div>
          </div>
        ))}
        {filtered.length === 0 && (
          <div className="rounded-2xl border border-slate-200 p-10 text-center text-sm text-slate-500">
            No notifications yet. Events from connected websites will appear here live.
          </div>
        )}
      </div>
    </div>
  );
}
