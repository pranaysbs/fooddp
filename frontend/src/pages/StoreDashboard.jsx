import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, parseApiError } from '../api/api';
import useLocations, { LocationPicker, NoLocations } from '../hooks/useLocations';
import { Card, ErrorBox, PageHeader, Spinner, Stat, usd } from '../components/ui';
import { formatWeight } from '../utils/market';
import { useAuth } from '../context/AuthContext';

export default function StoreDashboard() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const { locations, locationId, setLocationId, loading } = useLocations();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const fromUrl = Number(params.get('location'));
    if (fromUrl && locations.some((l) => l.id === fromUrl)) setLocationId(fromUrl);
  }, [params, locations]);

  useEffect(() => {
    if (!locationId) return;
    setData(null);
    api.get(`/hq/store/${locationId}`).then((r) => setData(r.data)).catch((e) => setError(parseApiError(e, 'Could not load this store')));
  }, [locationId]);

  if (!loading && locations.length === 0) return <div className="max-w-5xl mx-auto py-4 px-4"><NoLocations /></div>;
  if (!data) return <div className="max-w-5xl mx-auto py-4 px-4"><ErrorBox message={error} />{!error && <Spinner />}</div>;

  return (
    <div className="max-w-5xl mx-auto space-y-5 py-4 px-4">
      <PageHeader title={data.location.name} subtitle={`Today, ${new Date(`${data.location.today}T12:00:00`).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}`}>
        <LocationPicker locations={locations} locationId={locationId} setLocationId={setLocationId} />
        {['owner', 'admin'].includes(user?.role) && <Link to="/hq" className="text-sm font-semibold text-orange-600 self-center">All locations →</Link>}
      </PageHeader>
      <ErrorBox message={error} />

      {data.actions.length > 0 && (
        <Card title="To do">
          <ul className="space-y-2">
            {data.actions.map((a, i) => (
              <li key={i}><Link to={a.link} className="flex items-center justify-between gap-3 rounded-xl bg-orange-50 hover:bg-orange-100 px-3 py-2.5 text-sm font-semibold text-orange-900">
                {a.message}<span aria-hidden>→</span></Link></li>
            ))}
          </ul>
        </Card>
      )}

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Stat label="Sold today" value={data.today_sales.units == null ? '—' : Math.round(data.today_sales.units)} sub={data.today_sales.revenue_usd == null ? 'no sales entered yet' : usd(data.today_sales.revenue_usd)} />
        <Stat label="Prep today" value={data.prep.total ? `${data.prep.done}/${data.prep.total}` : '—'} sub="tasks done" />
        <Stat label="Waste, last 7 days" value={data.waste_last_7d.records ? usd(data.waste_last_7d.cost_usd) : '—'} sub={data.waste_last_7d.records ? formatWeight(data.waste_last_7d.lbs) : 'nothing logged'} tone={data.waste_last_7d.cost_usd ? 'red' : 'slate'} />
        <Stat label="Stock on hand" value={usd(data.inventory_value_usd)} />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Tomorrow's demand" action={<Link to="/forecast" className="text-sm font-semibold text-orange-600">Details</Link>}>
          {data.tomorrow_forecast.length === 0 ? <p className="text-sm text-slate-500">No forecast yet.</p> : (
            <table className="w-full text-sm"><tbody>
              {data.tomorrow_forecast.slice(0, 12).map((f) => (
                <tr key={f.menu_item_name} className="border-b border-slate-50">
                  <td className="py-1.5 font-semibold text-slate-800">{f.menu_item_name}</td>
                  <td className="py-1.5 text-right font-black">{Math.ceil(f.predicted_qty)}</td>
                  <td className="py-1.5 text-right text-xs text-slate-400 w-24">{f.lower_qty != null ? `${Math.round(f.lower_qty)}–${Math.round(f.upper_qty)}` : f.data_sufficiency === 'insufficient' ? 'new item' : ''}</td>
                </tr>
              ))}
            </tbody></table>
          )}
        </Card>
        <Card title="Low stock" action={<Link to="/purchasing" className="text-sm font-semibold text-orange-600">Order</Link>}>
          {data.low_stock.length === 0 ? <p className="text-sm text-slate-500">Nothing below its reorder level.</p> : (
            <ul className="space-y-1 text-sm">
              {data.low_stock.map((s) => (
                <li key={s.ingredient} className="flex justify-between"><span className="font-semibold">{s.ingredient}</span>
                  <span className="text-red-600">{s.on_hand} / {s.reorder_level} {s.unit}</span></li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
