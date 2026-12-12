import type { ServiceResult } from '../../api/analyticsApi';

export function GTMDashboard({ gtm }: { gtm: ServiceResult<Record<string, unknown>> }) {
  const d = (gtm.data || {}) as Record<string, unknown>;
  const containerId = String(d.container_id || '');
  const accountId = String(d.account_id || '');

  if (!gtm.connected || !gtm.data) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-slate-50 p-5 text-xs text-slate-700">
        <div className="font-semibold text-[#212121]">GTM Status: {gtm.status}</div>
        {containerId && (
          <div className="mt-1 text-slate-600">
            Container ID: <strong>{containerId}</strong>
            {accountId && <> • Account ID: <strong>{accountId}</strong></>}
          </div>
        )}
        <p className="mt-1 text-slate-500">{gtm.error || 'GTM Container ID is not configured.'}</p>
      </div>
    );
  }

  const tags = (d.tags as Array<{ name: string; type: string; paused: boolean }>) || [];
  const triggers = (d.triggers as Array<{ name: string; type: string }>) || [];
  const variables = (d.variables as Array<{ name: string; type: string }>) || [];
  const published = d.published_version as { version_id: string; name: string } | null;
  const latest = d.latest_version as { version_id: string; name: string } | null;

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-200 bg-white p-4 text-xs">
        <div className="space-y-1">
          <div><strong>Account:</strong> {String(d.account_name || d.account_id || '—')}</div>
          <div><strong>Container:</strong> {String(d.container_name || '')} ({String(d.container_id || '')}) • {String(d.container_type || '')}</div>
          <div><strong>Workspace:</strong> {String(d.workspace_name || 'Default')} • <strong>Status:</strong> {String(d.container_status || '')}</div>
          {published && <div><strong>Published Version:</strong> {published.name} (#{published.version_id})</div>}
          {latest && (
            <div>
              <strong>Latest Version:</strong> {latest.name} (#{latest.version_id})
              {published && latest.version_id !== published.version_id && (
                <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                  Newer version exists
                </span>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3 text-xs">
        <div className="rounded-2xl border border-slate-200 p-4">
          <h4 className="mb-2 font-semibold text-[#212121]">Tags ({tags.length})</h4>
          <div className="max-h-48 space-y-1 overflow-y-auto">
            {tags.map((t, i) => (
              <div key={`${t.name}-${i}`} className="flex justify-between py-1 border-b border-slate-100">
                <span className="truncate">{t.name}</span>
                <span className="text-slate-400">{t.type}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="rounded-2xl border border-slate-200 p-4">
          <h4 className="mb-2 font-semibold text-[#212121]">Triggers ({triggers.length})</h4>
          <div className="max-h-48 space-y-1 overflow-y-auto">
            {triggers.map((tr, i) => (
              <div key={`${tr.name}-${i}`} className="flex justify-between py-1 border-b border-slate-100">
                <span className="truncate">{tr.name}</span>
                <span className="text-slate-400">{tr.type}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="rounded-2xl border border-slate-200 p-4">
          <h4 className="mb-2 font-semibold text-[#212121]">Variables ({variables.length})</h4>
          <div className="max-h-48 space-y-1 overflow-y-auto">
            {variables.map((v, i) => (
              <div key={`${v.name}-${i}`} className="flex justify-between py-1 border-b border-slate-100">
                <span className="truncate">{v.name}</span>
                <span className="text-slate-400">{v.type}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
