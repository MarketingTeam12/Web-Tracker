import { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Activity,
  ArrowLeft,
  BarChart3,
  Bell,
  CheckCheck,
  FileText,
  Globe,
  LayoutDashboard,
  Menu,
  MonitorSmartphone,
  Radio,
  Target,
  Users,
  X,
} from 'lucide-react';
import { LiveChatWidget } from './LiveChatWidget';
import { useRealtime } from '../context/RealtimeContext';

const NAV_ITEMS = [
  { to: '/website-traker', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/website-traker/live-visitors', label: 'Live Visitors', icon: Radio },
  { to: '/website-traker/leads', label: 'Leads', icon: Target },
  { to: '/website-traker/websites', label: 'Websites', icon: Globe },
  { to: '/website-traker/integrations', label: 'Integrations', icon: BarChart3 },
  { to: '/website-traker/devices', label: 'Devices', icon: MonitorSmartphone },
  { to: '/website-traker/reports', label: 'Reports', icon: FileText },
  { to: '/website-traker/activity', label: 'Activity Log', icon: Activity },
  { to: '/website-traker/users', label: 'Website Visitors', icon: Users },
];

export function Layout() {
  const { notifications, unreadCount, markAsRead, markAllAsRead, wsConnected } = useRealtime();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const popoverRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  return (
    <div className="flex h-screen overflow-hidden bg-white text-[#212121]">
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/40 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex h-screen w-64 shrink-0 flex-col bg-[#0a1630] text-white transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-white/10 px-5">
          <div className="flex items-center gap-3">
            <div
              className="flex h-9 w-9 items-center justify-center rounded-lg shadow-sm"
              style={{ background: 'linear-gradient(135deg, #2563eb 0%, #0a1630 100%)' }}
            >
              <BarChart3 className="h-5 w-5 text-white" />
            </div>
            <div>
              <span className="text-base font-bold tracking-tight text-white">Website</span>{' '}
              <span className="text-base font-bold tracking-tight text-[#60a5fa]">Tracker</span>
            </div>
          </div>
          <button
            type="button"
            className="text-white/70 hover:text-white lg:hidden"
            onClick={() => setMobileOpen(false)}
            aria-label="Close sidebar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1.5 overflow-y-auto px-3 py-5">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `group flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all ${
                  isActive
                    ? 'bg-[#2563eb] text-white shadow-md shadow-blue-950/40'
                    : 'text-white/85 hover:bg-[#2563eb]/20 hover:text-white'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <Icon
                    className={`h-5 w-5 transition-colors ${
                      isActive ? 'text-white' : 'text-[#60a5fa] group-hover:text-white'
                    }`}
                  />
                  <span>{label}</span>
                </>
              )}
            </NavLink>
          ))}

          <a
            href="https://one.honeytranslation.com/"
            onClick={() => setMobileOpen(false)}
            className="group mt-3 flex items-center gap-3 rounded-xl border border-white/10 px-3.5 py-2.5 text-sm font-medium text-white/85 transition-all hover:bg-[#2563eb]/20 hover:text-white"
          >
            <ArrowLeft className="h-5 w-5 text-[#60a5fa] transition-colors group-hover:text-white" />
            <span>Back to Honey One</span>
          </a>
        </nav>
      </aside>

      {/* Main Area */}
      <div className="flex h-screen min-w-0 flex-1 flex-col overflow-y-auto bg-white">
        <header className="sticky top-0 z-20 flex min-h-16 shrink-0 items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
          <div className="flex flex-1 items-center gap-3">
            <button
              type="button"
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open sidebar"
            >
              <Menu className="h-5 w-5" />
            </button>
          </div>

          <div className="flex items-center gap-2.5">
            {/* Topbar Notification Bell + Popover */}
            <div className="relative" ref={popoverRef}>
              <button
                type="button"
                onClick={() => {
                  const nextOpen = !notifOpen;
                  setNotifOpen(nextOpen);
                  if (nextOpen && unreadCount > 0) {
                    markAllAsRead();
                  }
                }}
                title={wsConnected ? 'Live Notifications Connected' : 'Notifications'}
                className="relative rounded-xl border border-slate-200 bg-slate-50 p-2 text-slate-600 hover:text-[#2563eb]"
                aria-label="Toggle notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 sm:w-96 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl z-50">
                  <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
                    <div className="text-sm font-bold text-[#212121]">
                      Notifications {unreadCount > 0 && <span className="text-[#2563eb]">({unreadCount})</span>}
                    </div>
                    <button
                      type="button"
                      onClick={() => markAllAsRead()}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-[#2563eb] hover:underline"
                    >
                      <CheckCheck className="h-3.5 w-3.5" /> Mark all read
                    </button>
                  </div>

                  <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
                    {notifications.slice(0, 8).map((n) => (
                      <div
                        key={n.id}
                        onClick={() => !n.is_read && markAsRead(n.id)}
                        className={`cursor-pointer px-4 py-3 text-xs transition hover:bg-slate-50 ${
                          n.is_read ? 'bg-white' : 'bg-blue-50/50'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#212121]">{n.title}</span>
                          {!n.is_read && <span className="h-2 w-2 shrink-0 rounded-full bg-[#2563eb]" />}
                        </div>
                        <p className="mt-0.5 text-slate-600">{n.message}</p>
                        <div className="mt-1 text-[10px] text-slate-400">
                          {n.domain} • {new Date(n.created_at).toLocaleTimeString()}
                        </div>
                      </div>
                    ))}
                    {notifications.length === 0 && (
                      <div className="px-4 py-8 text-center text-xs text-slate-400">
                        No notifications yet.
                      </div>
                    )}
                  </div>

                  <div className="border-t border-slate-200 bg-slate-50 px-4 py-2.5 text-center">
                    <button
                      type="button"
                      onClick={() => {
                        setNotifOpen(false);
                        navigate('/website-traker/notifications');
                      }}
                      className="text-xs font-semibold text-[#2563eb] hover:underline"
                    >
                      View all notifications →
                    </button>
                  </div>
                </div>
              )}
            </div>

            <div className="flex items-center gap-2">
              <div
                className="flex h-9 w-9 items-center justify-center rounded-full text-xs font-bold text-white"
                style={{ background: 'linear-gradient(135deg, #2563eb 0%, #0a1630 100%)' }}
              >
                WT
              </div>
              <div className="hidden text-left text-xs sm:block">
                <div className="font-semibold text-[#212121]">Honey Team</div>
              </div>
            </div>
          </div>
        </header>

        <main className="min-w-0 flex-1 bg-white p-4 sm:p-6">
          <Outlet />
        </main>
      </div>

      {/* Floating Live Chat / Chatbot Widget */}
      <LiveChatWidget />
    </div>
  );
}
