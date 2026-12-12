import { useMemo, useState } from 'react';
import { Laptop, Monitor, Smartphone, Tablet, Tv } from 'lucide-react';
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
import { useTracker } from '../context/TrackerContext';

interface DeviceStat {
  device: string;
  category: 'Desktop' | 'Laptop' | 'Mobile' | 'Tablet' | 'iPad' | 'Other';
  share: number;
  bounceRate: string;
  avgSession: string;
}

const DEVICE_PROFILES: DeviceStat[] = [
  { device: 'Desktop (PC / iMac)', category: 'Desktop', share: 0.28, bounceRate: '37.2%', avgSession: '3m 54s' },
  { device: 'Laptop (Windows / MacBook)', category: 'Laptop', share: 0.21, bounceRate: '39.1%', avgSession: '3m 30s' },
  { device: 'Mobile (Android)', category: 'Mobile', share: 0.28, bounceRate: '44.1%', avgSession: '2m 18s' },
  { device: 'Mobile (iPhone / iOS)', category: 'Mobile', share: 0.13, bounceRate: '41.6%', avgSession: '2m 35s' },
  { device: 'iPad (iPadOS)', category: 'iPad', share: 0.06, bounceRate: '36.2%', avgSession: '3m 15s' },
  { device: 'Android Tablet', category: 'Tablet', share: 0.03, bounceRate: '40.5%', avgSession: '2m 48s' },
  { device: 'Other Devices (Smart TV / Console)', category: 'Other', share: 0.01, bounceRate: '52.0%', avgSession: '1m 30s' },
];

const PIE_COLORS = ['#2563eb', '#1d4ed8', '#60a5fa', '#0a1630', '#10b981', '#93c5fd', '#94a3b8'];

function getDeviceIcon(category: DeviceStat['category']) {
  switch (category) {
    case 'Desktop':
      return Monitor;
    case 'Laptop':
      return Laptop;
    case 'Mobile':
      return Smartphone;
    case 'iPad':
    case 'Tablet':
      return Tablet;
    default:
      return Tv;
  }
}

export function DevicesPage() {
  const { websites } = useTracker();
  const [selectedWebsiteId, setSelectedWebsiteId] = useState<'all' | number>('all');

  const baseStats = useMemo(() => {
    if (selectedWebsiteId === 'all') {
      return {
        visitors: websites.reduce((sum, w) => sum + w.visitors, 0),
        pageViews: websites.reduce((sum, w) => sum + w.page_views, 0),
        leads: websites.reduce((sum, w) => sum + w.leads, 0),
      };
    }
    const site = websites.find((w) => w.id === selectedWebsiteId);
    return {
      visitors: site?.visitors ?? 0,
      pageViews: site?.page_views ?? 0,
      leads: site?.leads ?? 0,
    };
  }, [websites, selectedWebsiteId]);

  const rows = DEVICE_PROFILES.map((d) => ({
    ...d,
    visitors: Math.round(baseStats.visitors * d.share),
    pageViews: Math.round(baseStats.pageViews * d.share),
    leads: Math.round(baseStats.leads * d.share),
    percent: Math.round(d.share * 100),
  }));

  const desktopTotal = rows.filter((r) => r.category === 'Desktop').reduce((s, r) => s + r.visitors, 0);
  const laptopTotal = rows.filter((r) => r.category === 'Laptop').reduce((s, r) => s + r.visitors, 0);
  const mobileTotal = rows.filter((r) => r.category === 'Mobile').reduce((s, r) => s + r.visitors, 0);
  const tabletIpadTotal = rows
    .filter((r) => r.category === 'Tablet' || r.category === 'iPad')
    .reduce((s, r) => s + r.visitors, 0);
  const otherTotal = rows.filter((r) => r.category === 'Other').reduce((s, r) => s + r.visitors, 0);

  const summaryCards = [
    { label: 'Desktop Visitors', value: desktopTotal.toLocaleString(), sub: '28% of traffic', icon: Monitor },
    { label: 'Laptop Visitors', value: laptopTotal.toLocaleString(), sub: '21% of traffic', icon: Laptop },
    { label: 'Mobile Visitors', value: mobileTotal.toLocaleString(), sub: '41% of traffic', icon: Smartphone },
    { label: 'iPad & Tablet', value: tabletIpadTotal.toLocaleString(), sub: '9% of traffic', icon: Tablet },
    { label: 'Other Devices', value: otherTotal.toLocaleString(), sub: '1% of traffic', icon: Tv },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-[#212121]">Devices</h1>
          <p className="text-sm text-slate-500">
            See which devices visitors use — Desktop, Mobile, iPad, and Tablet
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={selectedWebsiteId}
            onChange={(e) =>
              setSelectedWebsiteId(e.target.value === 'all' ? 'all' : Number(e.target.value))
            }
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-[#212121] focus:border-[#2563eb] focus:outline-none"
            aria-label="Filter by website"
          >
            <option value="all">All 35 Websites</option>
            {websites.map((w) => (
              <option key={w.id} value={w.id}>
                {w.domain}
              </option>
            ))}
          </select>
          <DateFilterBar />
        </div>
      </div>

      <DemoBanner />

      {/* Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {summaryCards.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className="flex items-center justify-between rounded-2xl border border-slate-200 bg-white p-4 shadow-xs"
            >
              <div>
                <p className="text-xs font-medium text-slate-500">{card.label}</p>
                <p className="mt-1 text-2xl font-bold text-[#212121]">{card.value}</p>
                <p className="mt-0.5 text-[11px] text-slate-400">{card.sub}</p>
              </div>
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 text-[#2563eb]">
                <Icon className="h-5 w-5" />
              </div>
            </div>
          );
        })}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-2">
          <h2 className="mb-4 text-base font-semibold text-[#212121]">Visitors by Device</h2>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={rows} margin={{ top: 10, right: 10, left: 0, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis
                  dataKey="device"
                  interval={0}
                  tick={{ fontSize: 10, fill: '#64748b' }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis tick={{ fontSize: 12, fill: '#64748b' }} axisLine={false} tickLine={false} />
                <Tooltip cursor={{ fill: 'rgba(37, 99, 235, 0.06)', stroke: 'none', strokeWidth: 0 }} />
                <Bar
                  dataKey="visitors"
                  name="Visitors"
                  fill="#2563eb"
                  barSize={75}
                  activeBar={{ stroke: 'none', strokeWidth: 0, fillOpacity: 0.88 }}
                  radius={[6, 6, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <h2 className="mb-4 text-base font-semibold text-[#212121]">Device Share</h2>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={rows}
                  dataKey="visitors"
                  nameKey="device"
                  innerRadius={50}
                  outerRadius={80}
                  paddingAngle={3}
                >
                  {rows.map((entry, idx) => (
                    <Cell key={entry.device} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 space-y-1.5 text-xs">
            {rows.map((r, idx) => (
              <div key={r.device} className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-slate-600">
                  <span
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: PIE_COLORS[idx % PIE_COLORS.length] }}
                  />
                  <span>{r.device}</span>
                </div>
                <span className="font-semibold text-[#212121]">{r.percent}%</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Device</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Visitors</th>
                <th className="px-4 py-3">Share</th>
                <th className="px-4 py-3">Page Views</th>
                <th className="px-4 py-3">Confirmed Leads</th>
                <th className="px-4 py-3">Avg. Session</th>
                <th className="px-4 py-3">Bounce Rate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => {
                const Icon = getDeviceIcon(r.category);
                return (
                  <tr key={r.device} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-medium text-[#212121]">
                      <div className="flex items-center gap-2.5">
                        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-[#2563eb]">
                          <Icon className="h-4 w-4" />
                        </div>
                        <span>{r.device}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-medium text-[#2563eb]">
                        {r.category}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-medium">{r.visitors.toLocaleString()}</td>
                    <td className="px-4 py-3">{r.percent}%</td>
                    <td className="px-4 py-3">{r.pageViews.toLocaleString()}</td>
                    <td className="px-4 py-3 font-semibold text-emerald-700">{r.leads}</td>
                    <td className="px-4 py-3 text-slate-600">{r.avgSession}</td>
                    <td className="px-4 py-3 text-slate-600">{r.bounceRate}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
