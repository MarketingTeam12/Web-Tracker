import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Edit3,
  RefreshCw,
  Search,
  X,
} from 'lucide-react';
import {
  analyticsApi,
  type ConnectionsMatrixResponse,
  type GA4PropertyOption,
  type GSCPropertyOption,
  type GTMContainerOption,
  type ProviderConnectionState,
  type WebsiteConnectionRow,
} from '../../api/analyticsApi';
import { apiClient } from '../../api/client';
import { useTracker } from '../../context/TrackerContext';
import { IntegrationStatus } from './IntegrationStatus';

function formatFriendlyError(raw: string): string {
  if (!raw) return '';
  const lower = raw.toLowerCase();
  if (
    lower.includes('invalid_grant') ||
    lower.includes('expired or revoked') ||
    lower.includes('credentials') ||
    lower.includes('401') ||
    lower.includes('oauth')
  ) {
    return 'Google authorization expired — reconnect Google';
  }
  if (lower.includes('403') || lower.includes('forbidden') || lower.includes('permission')) {
    return 'Domain verification needed in Search Console';
  }
  if (lower.includes('429') || lower.includes('rate limit') || lower.includes('quota')) {
    return 'Rate limit reached — try again later';
  }
  if (lower.includes('clarity_') || (lower.includes('token') && !lower.includes('gtm'))) {
    return 'Clarity API token not configured';
  }
  return 'Connection error — click refresh to retry';
}

function ProviderCell({
  state,
  idLabel,
}: {
  state: ProviderConnectionState;
  idLabel: string;
}) {
  const friendlyErr = formatFriendlyError(state.error);
  return (
    <div className="flex flex-col items-start gap-1.5">
      <IntegrationStatus status={state.status} />
      <div className="w-full truncate pl-0.5 text-[11px] text-slate-500" title={idLabel || 'Not mapped'}>
        {idLabel || '—'}
      </div>
      {friendlyErr && (
        <div
          className="flex items-start gap-1 pl-0.5 text-[11px] leading-tight text-red-600"
          title={friendlyErr}
        >
          <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
          <span className="line-clamp-2">{friendlyErr}</span>
        </div>
      )}
    </div>
  );
}

export function ConnectionsMappingPanel() {
  const { currentRole } = useTracker();
  const isDeveloper = currentRole === 'Developer';

  const [data, setData] = useState<ConnectionsMatrixResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [filterMode, setFilterMode] = useState<'all' | 'errors' | 'unmapped'>('all');
  const [syncingAll, setSyncingAll] = useState(false);
  const [refreshingId, setRefreshingId] = useState<number | null>(null);
  const [actionMsg, setActionMsg] = useState('');

  const [editingRow, setEditingRow] = useState<WebsiteConnectionRow | null>(null);
  const [savingMap, setSavingMap] = useState(false);
  const [ga4Options, setGa4Options] = useState<GA4PropertyOption[]>([]);
  const [gtmOptions, setGtmOptions] = useState<GTMContainerOption[]>([]);
  const [gtmLoading, setGtmLoading] = useState(false);
  const [gtmDiscovering, setGtmDiscovering] = useState(false);
  const [gtmError, setGtmError] = useState('');
  const [gscOptions, setGscOptions] = useState<GSCPropertyOption[]>([]);
  const [mapForm, setMapForm] = useState({
    ga4_property_id: '',
    ga4_measurement_id: '',
    gtm_account_id: '',
    gtm_container_id: '',
    gsc_site_url: '',
    clarity_project_id: '',
  });

  const loadMatrix = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await analyticsApi.get<ConnectionsMatrixResponse>('/connections/');
      setData(res.data);
    } catch {
      setError('Unable to load integration connections from backend.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMatrix();
  }, [loadMatrix]);

  const handleRefreshSite = async (websiteId: number) => {
    setRefreshingId(websiteId);
    setActionMsg('');
    try {
      await analyticsApi.post(
        `/website/${websiteId}/refresh/`,
        {},
        { headers: { 'X-User-Role': currentRole } }
      );
      await loadMatrix();
      setActionMsg(`Refreshed integrations for website #${websiteId}.`);
    } catch {
      setActionMsg(`Failed to refresh website #${websiteId}.`);
    } finally {
      setRefreshingId(null);
    }
  };

  const handleSyncAll = async () => {
    setSyncingAll(true);
    setActionMsg('');
    try {
      const res = await analyticsApi.post<{ synced_websites: number }>(
        '/refresh-all/',
        {},
        { timeout: 120000, headers: { 'X-User-Role': currentRole } }
      );
      await loadMatrix();
      setActionMsg(`Synced ${res.data.synced_websites} websites into PostgreSQL.`);
    } catch {
      setActionMsg('Bulk sync failed or timed out. Check backend logs.');
    } finally {
      setSyncingAll(false);
    }
  };

  const openEditModal = (row: WebsiteConnectionRow) => {
    setEditingRow(row);
    setMapForm({
      ga4_property_id: row.ga4_property_id || '',
      ga4_measurement_id: row.ga4_measurement_id || '',
      gtm_account_id: row.gtm_account_id || '',
      gtm_container_id: row.gtm_container_id || '',
      gsc_site_url: row.gsc_site_url || '',
      clarity_project_id: row.clarity_project_id || '',
    });
    if (ga4Options.length === 0) {
      analyticsApi
        .get<{ connected: boolean; properties: GA4PropertyOption[] }>('/ga4/properties/')
        .then((res) => {
          if (res.data.connected && Array.isArray(res.data.properties)) {
            setGa4Options(res.data.properties);
          }
        })
        .catch(() => {});
    }
    if (gtmOptions.length === 0 && !gtmLoading) {
      setGtmLoading(true);
      setGtmError('');
      analyticsApi
        .get<{ connected: boolean; containers: GTMContainerOption[]; error?: string }>('/gtm/containers/')
        .then((res) => {
          if (Array.isArray(res.data.containers)) {
            setGtmOptions(res.data.containers);
          }
          if (res.data.error) setGtmError(res.data.error);
        })
        .catch(() => setGtmError('Failed to load mapped GTM containers.'))
        .finally(() => setGtmLoading(false));
    }
    if (gscOptions.length === 0) {
      analyticsApi
        .get<{ connected: boolean; properties: GSCPropertyOption[] }>('/gsc/properties/')
        .then((res) => {
          if (res.data.connected && Array.isArray(res.data.properties)) {
            setGscOptions(res.data.properties);
          }
        })
        .catch(() => {});
    }
  };

  const handleDiscoverGtm = async () => {
    if (gtmDiscovering) return;
    setGtmDiscovering(true);
    setGtmError('');
    try {
      const res = await analyticsApi.get<{
        connected: boolean;
        containers: GTMContainerOption[];
        error?: string;
        warnings?: string[];
      }>('/gtm/containers/', { params: { discover: 1, force: 1 } });
      if (Array.isArray(res.data.containers)) {
        setGtmOptions(res.data.containers);
      }
      if (res.data.error) {
        setGtmError(res.data.error);
      } else if (res.data.warnings && res.data.warnings.length > 0) {
        setGtmError(res.data.warnings[0]);
      }
    } catch {
      setGtmError('GTM discovery request failed or timed out.');
    } finally {
      setGtmDiscovering(false);
    }
  };

  const handleSaveMapping = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingRow) return;
    setSavingMap(true);
    try {
      await apiClient.patch(
        `/websites/${editingRow.website_id}/tracking/`,
        mapForm,
        { headers: { 'X-User-Role': currentRole } }
      );
      setEditingRow(null);
      await loadMatrix();
      setActionMsg(`Saved mapping for ${editingRow.domain}.`);
    } catch {
      setActionMsg(`Failed to save mapping for ${editingRow.domain}.`);
    } finally {
      setSavingMap(false);
    }
  };

  const filtered = useMemo(() => {
    const rows = data?.websites ?? [];
    const q = search.trim().toLowerCase();
    return rows.filter((r) => {
      const matchQ =
        !q || r.website_name.toLowerCase().includes(q) || r.domain.toLowerCase().includes(q);
      if (!matchQ) return false;
      if (filterMode === 'errors') {
        return (
          r.ga4.status === 'Error' ||
          r.gtm.status === 'Error' ||
          r.gsc.status === 'Error' ||
          r.clarity.status === 'Error'
        );
      }
      if (filterMode === 'unmapped') {
        return !r.ga4_property_id || !r.gtm_container_id || !r.gsc_site_url || !r.clarity_project_id;
      }
      return true;
    });
  }, [data, search, filterMode]);

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
        Loading 35-website integration status from PostgreSQL...
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {isDeveloper && (
        <div className="flex flex-wrap items-center justify-end gap-2">
          <button
            type="button"
            onClick={async () => {
              try {
                const res = await analyticsApi.get<{ authorization_url?: string; error?: string }>('/google/oauth/start/');
                if (res.data?.authorization_url) {
                  window.location.href = res.data.authorization_url;
                } else {
                  setActionMsg(res.data?.error || 'Could not start Google OAuth.');
                }
              } catch {
                setActionMsg('Failed to reach /api/analytics/google/oauth/start/.');
              }
            }}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-[#212121] hover:border-[#2563eb] hover:text-[#2563eb]"
          >
            Reconnect Google
          </button>
          <button
            type="button"
            disabled={syncingAll}
            onClick={handleSyncAll}
            className="wt-gradient-btn inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${syncingAll ? 'animate-spin' : ''}`} />
            {syncingAll ? 'Syncing All 35...' : 'Sync All Websites'}
          </button>
        </div>
      )}

      {actionMsg && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs font-medium text-[#0a1630]">
          {actionMsg}
        </div>
      )}

      {/* Summary Pills */}
      {data && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {[
            { label: 'Total Websites', val: data.total_websites },
            { label: 'GA4 Connected', val: data.summary.ga4_connected },
            { label: 'GTM Connected', val: data.summary.gtm_connected },
            { label: 'GSC Connected', val: data.summary.gsc_connected },
            { label: 'Clarity Connected', val: data.summary.clarity_connected },
            { label: 'With Errors', val: data.summary.with_errors },
          ].map((c) => (
            <div key={c.label} className="rounded-xl border border-slate-200 bg-white p-3">
              <p className="text-[11px] font-medium text-slate-500">{c.label}</p>
              <p className="mt-1 text-lg font-bold text-[#212121]">{c.val}</p>
            </div>
          ))}
        </div>
      )}

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search domain or website..."
            className="w-full rounded-xl border border-slate-200 py-2 pl-9 pr-3 text-xs focus:border-[#2563eb] focus:outline-none"
          />
        </div>
        <div className="flex flex-wrap gap-2">
          {(['all', 'errors', 'unmapped'] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setFilterMode(m)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold capitalize ${
                filterMode === m
                  ? 'bg-[#2563eb] text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {m === 'all' ? 'All 35' : m === 'errors' ? 'With Errors' : 'Incomplete Mapping'}
            </button>
          ))}
        </div>
      </div>

      {/* 35-Website Matrix Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1220px] table-fixed text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase text-slate-500">
              <tr>
                <th className="w-48 px-4 py-3.5">Website</th>
                <th className="w-44 px-4 py-3.5">GA4</th>
                <th className="w-44 px-4 py-3.5">GTM</th>
                <th className="w-48 px-4 py-3.5">Search Console</th>
                <th className="w-44 px-4 py-3.5">Microsoft Clarity</th>
                <th className="w-36 px-4 py-3.5">Last Synced</th>
                <th className="w-28 px-4 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((row) => (
                <tr key={row.website_id} className="align-middle hover:bg-blue-50/20">
                  <td className="px-4 py-3.5">
                    <Link
                      to={`/website-traker/websites/${row.website_id}`}
                      className="font-semibold text-[#212121] hover:text-[#2563eb] hover:underline"
                    >
                      {row.website_name}
                    </Link>
                    <div className="mt-0.5 text-[11px] text-[#2563eb]">{row.domain}</div>
                  </td>
                  <td className="px-4 py-3.5">
                    <ProviderCell
                      state={row.ga4}
                      idLabel={
                        row.ga4_property_id
                          ? `${row.ga4_property_id}${row.ga4_measurement_id ? ` (${row.ga4_measurement_id})` : ''}`
                          : ''
                      }
                    />
                  </td>
                  <td className="px-4 py-3.5">
                    <ProviderCell state={row.gtm} idLabel={row.gtm_container_id} />
                  </td>
                  <td className="px-4 py-3.5">
                    <ProviderCell state={row.gsc} idLabel={row.gsc_site_url} />
                  </td>
                  <td className="px-4 py-3.5">
                    <ProviderCell state={row.clarity} idLabel={row.clarity_project_id} />
                  </td>
                  <td className="px-4 py-3.5 text-slate-500">
                    {row.last_synced ? new Date(row.last_synced).toLocaleString() : 'Never'}
                  </td>
                  <td className="px-4 py-3.5 text-right">
                    <div className="inline-flex items-center gap-1.5">
                      {isDeveloper && (
                        <>
                          <button
                            type="button"
                            onClick={() => openEditModal(row)}
                            className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:border-[#2563eb] hover:text-[#2563eb]"
                            title="Edit IDs"
                          >
                            <Edit3 className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            disabled={refreshingId === row.website_id}
                            onClick={() => handleRefreshSite(row.website_id)}
                            className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:border-[#2563eb] hover:text-[#2563eb] disabled:opacity-40"
                            title="Sync Website"
                          >
                            <RefreshCw
                              className={`h-3.5 w-3.5 ${refreshingId === row.website_id ? 'animate-spin text-[#2563eb]' : ''}`}
                            />
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Edit Mapping Modal */}
      {editingRow && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h3 className="text-base font-bold text-[#212121]">
                  Edit Integration Mapping
                </h3>
                <p className="text-xs text-slate-500">{editingRow.domain}</p>
              </div>
              <button
                type="button"
                onClick={() => setEditingRow(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleSaveMapping} className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <label className="block">
                  <span className="font-medium text-slate-600">GA4 Property ID</span>
                  {ga4Options.length > 0 && (
                    <select
                      value={ga4Options.some((p) => p.property_id === mapForm.ga4_property_id) ? mapForm.ga4_property_id : ''}
                      onChange={(e) => {
                        if (e.target.value) setMapForm({ ...mapForm, ga4_property_id: e.target.value });
                      }}
                      className="mt-1 w-full rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-[11px]"
                    >
                      <option value="">-- Select discovered GA4 property --</option>
                      {ga4Options.map((p) => (
                        <option key={p.property_id} value={p.property_id}>
                          {p.display_name} ({p.account_name}) — {p.property_id}
                        </option>
                      ))}
                    </select>
                  )}
                  <input
                    value={mapForm.ga4_property_id}
                    onChange={(e) => setMapForm({ ...mapForm, ga4_property_id: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                    placeholder="e.g. 476871794"
                  />
                </label>
                <label className="block">
                  <span className="font-medium text-slate-600">GA4 Measurement ID</span>
                  <input
                    value={mapForm.ga4_measurement_id}
                    onChange={(e) => setMapForm({ ...mapForm, ga4_measurement_id: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                    placeholder="e.g. G-XXXXXXXXXX"
                  />
                </label>
                <label className="block">
                  <span className="font-medium text-slate-600">GTM Account ID</span>
                  <input
                    value={mapForm.gtm_account_id}
                    onChange={(e) => setMapForm({ ...mapForm, gtm_account_id: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                  />
                </label>
                <label className="block">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-slate-600">GTM Container ID</span>
                    <button
                      type="button"
                      disabled={gtmDiscovering}
                      onClick={handleDiscoverGtm}
                      className="inline-flex items-center gap-1 text-[11px] font-medium text-[#2563eb] hover:underline disabled:opacity-50"
                    >
                      <RefreshCw className={`h-3 w-3 ${gtmDiscovering ? 'animate-spin' : ''}`} />
                      {gtmDiscovering ? 'Discovering...' : gtmError ? 'Retry Discovery' : 'Discover from Google'}
                    </button>
                  </div>
                  {gtmLoading ? (
                    <div className="mt-1 text-[11px] text-slate-400">Loading mapped GTM containers...</div>
                  ) : gtmOptions.length > 0 ? (
                    <select
                      value={gtmOptions.some((c) => c.container_id === mapForm.gtm_container_id) ? mapForm.gtm_container_id : ''}
                      onChange={(e) => {
                        const found = gtmOptions.find((c) => c.container_id === e.target.value);
                        if (found) {
                          setMapForm({
                            ...mapForm,
                            gtm_account_id: found.account_id,
                            gtm_container_id: found.container_id,
                          });
                        }
                      }}
                      className="mt-1 w-full rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-[11px]"
                    >
                      <option value="">-- Select GTM container ({gtmOptions.length}) --</option>
                      {gtmOptions.map((c) => (
                        <option key={`${c.account_id}-${c.container_id}`} value={c.container_id}>
                          {c.container_name} ({c.container_id})
                        </option>
                      ))}
                    </select>
                  ) : (
                    <div className="mt-1 text-[11px] text-slate-400">No GTM containers mapped yet.</div>
                  )}
                  {gtmError && (
                    <div className="mt-1 text-[11px] text-amber-700">{gtmError}</div>
                  )}
                  <input
                    value={mapForm.gtm_container_id}
                    onChange={(e) => setMapForm({ ...mapForm, gtm_container_id: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                    placeholder="e.g. GTM-XXXXXXX"
                  />
                </label>
              </div>
              <label className="block">
                <span className="font-medium text-slate-600">Search Console Property URL</span>
                {gscOptions.length > 0 && (
                  <select
                    value={gscOptions.some((s) => s.site_url === mapForm.gsc_site_url) ? mapForm.gsc_site_url : ''}
                    onChange={(e) => {
                      if (e.target.value) setMapForm({ ...mapForm, gsc_site_url: e.target.value });
                    }}
                    className="mt-1 w-full rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-[11px]"
                  >
                    <option value="">-- Select Search Console property --</option>
                    {gscOptions.map((s) => (
                      <option key={s.site_url} value={s.site_url}>
                        {s.site_url} ({s.permission_level})
                      </option>
                    ))}
                  </select>
                )}
                <input
                  value={mapForm.gsc_site_url}
                  onChange={(e) => setMapForm({ ...mapForm, gsc_site_url: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                  placeholder="e.g. sc-domain:example.com"
                />
              </label>
              <label className="block">
                <span className="font-medium text-slate-600">Microsoft Clarity Project ID</span>
                <input
                  value={mapForm.clarity_project_id}
                  onChange={(e) => setMapForm({ ...mapForm, clarity_project_id: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </label>
              <div className="flex justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setEditingRow(null)}
                  className="rounded-xl border border-slate-200 px-4 py-2 font-semibold text-slate-600"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={savingMap}
                  className="wt-gradient-btn rounded-xl px-4 py-2 font-semibold text-white disabled:opacity-50"
                >
                  {savingMap ? 'Saving...' : 'Save Mapping'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
