import React, { useCallback, useEffect, useState } from 'react';
import { api, parseApiError } from '../api/api';
import useLocations, { LocationPicker, NoLocations } from '../hooks/useLocations';
import { Card, ErrorBox, PageHeader, Spinner, Stat, btn, fmtDate, input, usd } from '../components/ui';

const TYPES = [
  ['purchase', 'Delivery received'], ['count', 'Stock count'], ['usage', 'Used'],
  ['waste', 'Thrown out'], ['adjustment', 'Correction (+/−)'],
];

export default function Stock() {
  const { locations, locationId, setLocationId, loading } = useLocations();
  const [ingredients, setIngredients] = useState([]);
  const [valuation, setValuation] = useState(null);
  const [alerts, setAlerts] = useState(null);
  const [moves, setMoves] = useState([]);
  const [f, setF] = useState({ movement_type: 'purchase', ingredient_id: '', quantity: '', unit_cost: '', supplier: '', invoice_ref: '', expires_on: '' });
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    if (!locationId) return;
    try {
      const [i, v, a, m] = await Promise.all([api.get('/menu/ingredients'), api.get(`/stock/valuation?location_id=${locationId}`),
        api.get(`/stock/alerts?location_id=${locationId}`), api.get(`/stock/movements?location_id=${locationId}&days=30`)]);
      setIngredients(i.data); setValuation(v.data); setAlerts(a.data); setMoves(m.data);
    } catch (e) { setError(parseApiError(e, 'Could not load stock')); }
  }, [locationId]);
  useEffect(() => { load(); }, [load]);

  const submit = async (e) => {
    e.preventDefault(); setError(''); setMsg('');
    const n = (v) => (v === '' ? null : Number(v));
    try {
      const r = await api.post('/stock/movements', {
        location_id: locationId, ingredient_id: Number(f.ingredient_id), movement_type: f.movement_type, quantity: Number(f.quantity),
        unit_cost: f.movement_type === 'purchase' ? n(f.unit_cost) : null, supplier: f.supplier || null,
        invoice_ref: f.invoice_ref || null, expires_on: f.expires_on || null,
      });
      setMsg(`${r.data.ingredient}: now ${r.data.current_stock} ${r.data.unit}`);
      setF((p) => ({ ...p, quantity: '', unit_cost: '', invoice_ref: '', expires_on: '' }));
      load();
    } catch (err) { setError(parseApiError(err, 'Could not save')); }
  };

  if (!loading && locations.length === 0) return <div className="max-w-5xl mx-auto py-4 px-4"><NoLocations /></div>;
  if (!valuation) return <div className="max-w-5xl mx-auto py-4 px-4"><ErrorBox message={error} />{!error && <Spinner />}</div>;
  const unit = ingredients.find((i) => i.id === Number(f.ingredient_id))?.unit || '';

  return (
    <div className="max-w-5xl mx-auto space-y-5 py-4 px-4">
      <PageHeader title="Stock" subtitle="Record deliveries and counts so purchasing and food cost use real numbers.">
        <LocationPicker locations={locations} locationId={locationId} setLocationId={setLocationId} />
      </PageHeader>
      <ErrorBox message={error} />

      <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
        <Stat label="Stock value" value={usd(valuation.total_value_usd)} sub={valuation.ingredients_without_cost.length ? `${valuation.ingredients_without_cost.length} item(s) missing a cost` : null} />
        <Stat label="Below reorder level" value={alerts?.low_stock.length ?? '—'} tone={alerts?.low_stock.length ? 'red' : 'slate'} />
        <Stat label="Expiring in 3 days" value={alerts?.expiring.length ?? '—'} tone={alerts?.expiring.length ? 'orange' : 'slate'} />
      </div>

      <Card title="Record a stock change">
        <form onSubmit={submit} className="grid gap-2 sm:grid-cols-3 text-sm">
          <select className={input} value={f.movement_type} onChange={(e) => setF({ ...f, movement_type: e.target.value })} aria-label="Type">
            {TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
          <select required className={input} value={f.ingredient_id} onChange={(e) => setF({ ...f, ingredient_id: e.target.value })} aria-label="Ingredient">
            <option value="">Ingredient…</option>{ingredients.map((i) => <option key={i.id} value={i.id}>{i.name} ({i.unit})</option>)}
          </select>
          <input required type="number" step="any" min={f.movement_type === 'adjustment' ? undefined : 0} className={input} value={f.quantity}
            onChange={(e) => setF({ ...f, quantity: e.target.value })} placeholder={f.movement_type === 'count' ? `Counted ${unit}` : `Quantity ${unit}`} aria-label="Quantity" />
          {f.movement_type === 'purchase' && (<>
            <input type="number" step="0.01" min="0" className={input} value={f.unit_cost} onChange={(e) => setF({ ...f, unit_cost: e.target.value })} placeholder={`$ per ${unit || 'unit'}`} aria-label="Unit cost" />
            <input className={input} value={f.supplier} onChange={(e) => setF({ ...f, supplier: e.target.value })} placeholder="Supplier" aria-label="Supplier" />
            <input className={input} value={f.invoice_ref} onChange={(e) => setF({ ...f, invoice_ref: e.target.value })} placeholder="Invoice #" aria-label="Invoice number" />
            <label className="flex items-center gap-2 sm:col-span-2">Use by<input type="date" className={input} value={f.expires_on} onChange={(e) => setF({ ...f, expires_on: e.target.value })} /></label>
          </>)}
          <button className={`${btn} sm:col-start-3`}>Save</button>
        </form>
        {msg && <p className="text-sm text-green-700 mt-2">{msg}</p>}
      </Card>

      {alerts?.expiring.length > 0 && (
        <Card title="Use soon">
          <ul className="text-sm space-y-1">{alerts.expiring.map((x, i) => (
            <li key={i} className={x.expired ? 'text-red-700' : 'text-amber-800'}>{x.ingredient}: delivery of {x.received_qty} {x.unit} {x.expired ? 'expired' : 'expires'} {fmtDate(x.expires_on)}</li>))}</ul>
        </Card>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="On hand">
          <table className="w-full text-sm"><tbody>{valuation.items.map((v) => (
            <tr key={v.ingredient_id} className="border-b border-slate-50"><td className="py-1.5 font-semibold">{v.ingredient}</td>
              <td className="py-1.5 text-right">{v.on_hand} {v.unit}</td><td className="py-1.5 text-right">{v.unit_cost == null ? 'no cost' : usd(v.value_usd, 2)}</td></tr>))}
          </tbody></table>
        </Card>
        <Card title="Last 30 days">
          {moves.length === 0 ? <p className="text-sm text-slate-500">No stock changes recorded yet.</p> : (
            <table className="w-full text-xs"><tbody>{moves.slice(0, 40).map((m) => (
              <tr key={m.id} className="border-b border-slate-50"><td className="py-1">{fmtDate(m.date)}</td><td className="py-1 capitalize">{m.type}</td>
                <td className="py-1 font-semibold">{m.ingredient}</td><td className="py-1 text-right">{m.quantity > 0 && m.type !== 'count' ? '+' : ''}{m.quantity} {m.unit}</td>
                <td className="py-1 text-right">{m.total_cost ? usd(m.total_cost, 2) : ''}</td></tr>))}
            </tbody></table>
          )}
        </Card>
      </div>
    </div>
  );
}
