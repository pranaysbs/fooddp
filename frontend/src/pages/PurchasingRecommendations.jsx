import React, { useEffect, useState } from 'react';
import { api, parseApiError } from '../api/api';
import { AlertTriangle, Clock, Info, AlertCircle } from 'lucide-react';
import { money } from '../utils/market';
import useLocations, { LocationPicker, NoLocations } from '../hooks/useLocations';

const URGENCY = {
  critical: { bg: 'bg-red-50 border-red-200', badge: 'bg-red-100 text-red-700', icon: <AlertTriangle className="w-4 h-4" />, label: 'Order today' },
  soon:     { bg: 'bg-amber-50 border-amber-200', badge: 'bg-amber-100 text-amber-700', icon: <Clock className="w-4 h-4" />, label: 'Order soon' },
  optional: { bg: 'bg-white border-slate-200', badge: 'bg-slate-100 text-slate-600', icon: <Info className="w-4 h-4" />, label: 'Plan ahead' },
};

const fmtDate = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });

export default function PurchasingRecommendations() {
  const { locations, locationId, setLocationId, loading: locLoading } = useLocations();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [horizon, setHorizon] = useState(7);

  useEffect(() => {
    if (!locationId) return;
    setLoading(true);
    setError('');
    api.get(`/purchasing/recommendations?location_id=${locationId}&horizon_days=${horizon}`)
      .then((res) => setData(res.data))
      .catch((e) => setError(parseApiError(e, 'Failed to load recommendations')))
      .finally(() => setLoading(false));
  }, [locationId, horizon]);

  if (!locLoading && locations.length === 0) return <div className="max-w-4xl mx-auto py-4 px-4"><NoLocations /></div>;

  const gaps = data?.gaps || {};

  return (
    <div className="max-w-4xl mx-auto space-y-6 py-4 px-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-slate-900">Purchasing</h1>
          <p className="text-slate-500 text-sm mt-1">What to order, how much, and by when, based on your forecast, recipes and current stock.</p>
        </div>
        <div className="flex flex-wrap gap-2 w-full sm:w-auto min-w-0">
          <LocationPicker locations={locations} locationId={locationId} setLocationId={setLocationId} />
          <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} aria-label="Planning horizon"
            className="border border-slate-200 rounded-xl px-3 py-2 text-sm font-semibold focus:outline-none focus:border-orange-400">
            <option value={3}>Next 3 days</option>
            <option value={7}>Next 7 days</option>
            <option value={14}>Next 14 days</option>
          </select>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 p-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">
          <AlertCircle className="w-4 h-4" /> {error}
        </div>
      )}

      {loading || !data ? (
        <div className="flex justify-center items-center min-h-48">
          <div className="w-8 h-8 border-4 border-orange-200 border-t-orange-500 rounded-full animate-spin" />
        </div>
      ) : (
        <>
          <div className="rounded-2xl border border-slate-200 bg-white p-4 flex items-center justify-between gap-4">
            <p className="font-bold text-slate-800 text-sm">{data.summary}</p>
            {data.total_estimated_cost_usd > 0 && (
              <div className="flex-shrink-0 text-right">
                <p className="text-xs text-slate-500">Estimated order total</p>
                <p className="text-xl font-black text-slate-900">{money(data.total_estimated_cost_usd, 2)}</p>
              </div>
            )}
          </div>

          {(gaps.items_without_recipe?.length > 0 || gaps.issues?.length > 0 || gaps.recipe_ingredients_not_in_inventory_list?.length > 0) && (
            <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 text-sm text-amber-800 space-y-1">
              <p className="font-bold">Some forecast demand isn't counted yet</p>
              {gaps.items_without_recipe?.length > 0 && (
                <p>No recipe for: {gaps.items_without_recipe.map((i) => i.menu_item_name).join(', ')}. <a className="underline font-semibold" href="/recipes">Add recipes</a></p>
              )}
              {gaps.recipe_ingredients_not_in_inventory_list?.length > 0 && (
                <p>Recipe ingredients not in your ingredient list: {gaps.recipe_ingredients_not_in_inventory_list.map((i) => i.ingredient_name).join(', ')}.</p>
              )}
              {gaps.issues?.map((m, i) => <p key={i}>{m}</p>)}
            </div>
          )}

          {data.recommendations.length > 0 ? (
            <div className="space-y-3">
              {data.recommendations.map((rec) => {
                const s = URGENCY[rec.urgency] || URGENCY.optional;
                return (
                  <div key={rec.ingredient_id} className={`rounded-2xl border p-4 ${s.bg}`}>
                    <div className="flex items-start justify-between gap-4">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap mb-1">
                          <h3 className="font-bold text-slate-900">{rec.ingredient_name}</h3>
                          <span className={`inline-flex items-center gap-1 text-xs font-bold px-2 py-0.5 rounded-full ${s.badge}`}>
                            {s.icon} {s.label}
                          </span>
                        </div>
                        <p className="text-sm text-slate-700">
                          Order by <strong>{fmtDate(rec.order_by)}</strong>
                          {rec.supplier ? <> from <strong>{rec.supplier}</strong></> : null}
                        </p>
                        <p className="text-xs text-slate-500 mt-1">{rec.reason}</p>
                        {rec.usage_source === 'average_usage' && (
                          <p className="text-xs text-amber-700 mt-1">Based on average usage. Link this ingredient to recipes for forecast-based ordering.</p>
                        )}
                      </div>
                      <div className="flex-shrink-0 text-right">
                        <p className="text-2xl font-black text-slate-900">{rec.to_purchase}</p>
                        <p className="text-xs text-slate-500">{rec.unit}{rec.packs ? ` · ${rec.packs} pack${rec.packs > 1 ? 's' : ''}` : ''}</p>
                        {rec.estimated_cost_usd > 0 && <p className="text-sm font-bold text-slate-700 mt-0.5">{money(rec.estimated_cost_usd, 2)}</p>}
                      </div>
                    </div>
                    <div className="mt-3 grid grid-cols-3 gap-3 text-xs">
                      <div className="bg-white/70 rounded-lg p-2"><p className="text-slate-400">On hand</p><p className="font-bold text-slate-700">{rec.current_stock} {rec.unit}</p></div>
                      <div className="bg-white/70 rounded-lg p-2"><p className="text-slate-400">Safety stock</p><p className="font-bold text-slate-700">{rec.safety_stock} {rec.unit}</p></div>
                      <div className="bg-white/70 rounded-lg p-2"><p className="text-slate-400">Needed ({horizon}d)</p><p className="font-bold text-slate-700">{rec.predicted_usage} {rec.unit}</p></div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center">
              <p className="font-bold text-slate-800">Nothing to order</p>
              <p className="text-sm text-slate-500 mt-1 max-w-md mx-auto">
                Either stock covers the next {horizon} days, or FoodSavo has no usage basis yet. Recommendations need
                stock levels on the Inventory page plus either recipes linked to a forecast or an average daily usage.
              </p>
            </div>
          )}
        </>
      )}
    </div>
  );
}
