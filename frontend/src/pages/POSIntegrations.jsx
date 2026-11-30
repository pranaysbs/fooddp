import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { RefreshCw } from 'lucide-react';
import { api, parseApiError } from '../api/api';
import useLocations, { LocationPicker } from '../hooks/useLocations';
import { Card, ErrorBox, PageHeader, Spinner, btn, btnGhost, input } from '../components/ui';
import { useAuth } from '../context/AuthContext';

const ERRORS = {
  square_denied: 'Square connection was cancelled.', square_state: 'The connection link expired. Try again.',
  square_location: 'That location no longer exists.', square_exchange: "Square didn't accept the connection. Try again.",
};

function ConnectionCard({ c, locName, onChange, canManage }) {
  const [logs, setLogs] = useState(null);
  const [sqLocs, setSqLocs] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const act = async (fn) => { setBusy(true); setErr(''); try { await fn(); onChange(); } catch (e) { setErr(parseApiError(e, 'Action failed')); } finally { setBusy(false); } };

  useEffect(() => { api.get(`/pos-integrations/${c.id}/logs`).then((r) => setLogs(r.data)).catch(() => setLogs([])); }, [c.id, c.last_sync]);
  useEffect(() => {
    if (c.status === 'needs_location' && canManage) api.get(`/pos-integrations/${c.id}/square-locations`).then((r) => setSqLocs(r.data)).catch(() => {});
  }, [c.id, c.status, canManage]);

  const legacy = c.status === 'legacy_unverified';
  return (
    <Card title={`${c.provider === 'square' ? 'Square' : c.provider} → ${locName}`} action={
      <span className={`text-xs font-bold px-2 py-0.5 rounded-full ${c.status === 'connected' ? 'bg-green-100 text-green-700' : legacy || c.status === 'error' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-700'}`}>
        {legacy ? 'Not verified' : c.status.replace('_', ' ')}</span>}>
      <ErrorBox message={err || c.last_error} />
      {legacy && <p className="text-sm text-slate-600">This connection was saved with the old API-key form and was never verified. Disconnect it and reconnect using Square sign-in.</p>}
      {c.status === 'needs_location' && sqLocs && (
        <div className="flex gap-2 items-center text-sm">
          <span>Which Square location is this store?</span>
          <select className={input} defaultValue="" onChange={(e) => act(() => api.put(`/pos-integrations/${c.id}`, { pos_location_id: e.target.value }))}>
            <option value="" disabled>Choose…</option>{sqLocs.map((l) => <option key={l.id} value={l.id}>{l.name || l.id}</option>)}
          </select>
        </div>
      )}
      {!legacy && (
        <p className="text-sm text-slate-600">
          Last successful sync: <strong>{c.last_sync ? new Date(c.last_sync).toLocaleString('en-US') : 'never'}</strong>.
          {' '}Syncs run when you press Sync (no automatic schedule yet). {c.environment === 'sandbox' && <em>Sandbox account.</em>}
        </p>
      )}
      <div className="flex gap-2 mt-3">
        {c.status === 'connected' && (
          <button className={btn} disabled={busy} onClick={() => act(() => api.post(`/pos-integrations/${c.id}/sync`))}>
            <RefreshCw className={`w-4 h-4 ${busy ? 'animate-spin' : ''}`} /> {busy ? 'Syncing…' : 'Sync now'}
          </button>
        )}
        {canManage && <button className={btnGhost} disabled={busy} onClick={() => window.confirm('Disconnect? Imported sales are kept.') && act(() => api.delete(`/pos-integrations/${c.id}`))}>Disconnect</button>}
      </div>
      {logs && logs.length > 0 && (
        <div className="mt-4 overflow-x-auto">
          <p className="text-xs font-bold text-slate-500 uppercase tracking-wider mb-1">Sync history</p>
          <table className="w-full text-xs"><tbody>
            {logs.slice(0, 8).map((l) => (
              <tr key={l.id} className="border-b border-slate-50">
                <td className="py-1">{l.completed_at ? new Date(l.completed_at).toLocaleString('en-US') : '—'}</td>
                <td className={`py-1 font-semibold ${l.status === 'completed' ? 'text-green-700' : 'text-red-600'}`}>{l.status}</td>
                <td className="py-1">{l.orders ?? 0} orders → {l.rows_imported ?? 0} item-day rows</td>
                <td className="py-1 text-slate-500">{l.errors?.join(' ')}</td>
              </tr>))}
          </tbody></table>
        </div>
      )}
    </Card>
  );
}

export default function POSIntegrations() {
  const { user } = useAuth();
  const canManage = ['owner', 'admin'].includes(user?.role);
  const [params] = useSearchParams();
  const { locations, locationId, setLocationId } = useLocations();
  const [providers, setProviders] = useState(null);
  const [conns, setConns] = useState([]);
  const [error, setError] = useState(ERRORS[params.get('error')] || '');

  const load = useCallback(() => {
    Promise.all([api.get('/pos-integrations/providers'), api.get('/pos-integrations/')])
      .then(([p, c]) => { setProviders(p.data); setConns(c.data); })
      .catch((e) => setError(parseApiError(e, 'Could not load integrations')));
  }, []);
  useEffect(() => { load(); }, [load]);

  const connectSquare = async () => {
    try {
      const r = await api.get(`/pos-integrations/square/authorize?location_id=${locationId}`);
      window.location.assign(r.data.authorize_url);
    } catch (e) { setError(parseApiError(e, 'Square connection is unavailable')); }
  };

  if (!providers) return <div className="max-w-4xl mx-auto py-4 px-4"><ErrorBox message={error} />{!error && <Spinner />}</div>;
  const nameOf = (id) => locations.find((l) => l.id === id)?.name || `Location ${id}`;

  return (
    <div className="max-w-4xl mx-auto space-y-5 py-4 px-4">
      <PageHeader title="POS integrations" subtitle="Bring item sales in automatically. FoodSavo only reads data; it never changes anything in your POS." />
      {params.get('connected') && <div className="p-3 rounded-xl bg-green-50 border border-green-200 text-sm text-green-800">Square connected. Press <strong>Sync now</strong> to import the last 90 days.</div>}
      <ErrorBox message={error} />

      <div className="grid gap-3 md:grid-cols-3">
        {providers.map((p) => (
          <div key={p.provider} className="bg-white rounded-2xl border border-slate-200 p-4 flex flex-col">
            <p className="font-black text-slate-900">{p.name}</p>
            <p className="text-xs text-slate-500 mt-1 flex-1">{p.detail || p.data}</p>
            {p.status === 'available' && canManage ? (
              <div className="mt-3 flex flex-col gap-2">
                <LocationPicker locations={locations} locationId={locationId} setLocationId={setLocationId} />
                <button className={btn} disabled={!locationId} onClick={connectSquare}>Connect {p.name}</button>
              </div>
            ) : (
              <p className="mt-3 text-xs font-bold text-slate-400 uppercase tracking-wider">
                {p.status === 'available' ? 'Owner/admin can connect' : p.status === 'not_configured' ? 'Not set up yet' : 'Use file import'}
              </p>
            )}
          </div>
        ))}
      </div>

      {conns.map((c) => <ConnectionCard key={c.id} c={c} locName={nameOf(c.location_id)} onChange={load} canManage={canManage} />)}
      {conns.length === 0 && <p className="text-sm text-slate-500">No POS connected. You can always <a href="/import" className="text-orange-600 underline font-semibold">import an item sales report</a> from any POS.</p>}
    </div>
  );
}
