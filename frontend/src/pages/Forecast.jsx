import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, parseApiError } from '../api/api';
import { AlertCircle, ChevronDown, ChevronUp, RefreshCw } from 'lucide-react';
import useLocations, { LocationPicker, NoLocations } from '../hooks/useLocations';
import { GroupBadge, TagPills, TierBadge } from '../components/ui';

const pct = (v) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(1)}%`);
const num = (v, d = 1) => (v === null || v === undefined ? '—' : Number(v).toFixed(d));
const dayLabel = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'numeric', day: 'numeric' });

const SUFFICIENCY = {
  sufficient: { cls: 'bg-green-100 text-green-700', label: '8+ weeks of data' },
  limited: { cls: 'bg-amber-100 text-amber-700', label: 'Limited history' },
  insufficient: { cls: 'bg-red-100 text-red-700', label: 'New item: rough estimate' },
};

const METHOD_LABEL = {
  xgboost: 'XGBoost model',
  seasonal_naive: 'Same weekday last week',
  cold_start: 'Starter estimate (median)',
};

function MetricsTable({ backtest }) {
  if (!backtest?.available) {
    return <p className="text-sm text-slate-500">Backtesting starts once there are 4 weeks of sales history.</p>;
  }
  const rows = [['Baseline (same weekday last week)', backtest.seasonal_naive], ['XGBoost', backtest.xgboost]];
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-xs font-bold text-slate-500 uppercase tracking-wider border-b border-slate-100">
            <th className="pb-2 text-left">Method</th>
            <th className="pb-2 text-right" title="Average units the forecast missed by">MAE</th>
            <th className="pb-2 text-right" title="Total error ÷ total units sold">WAPE</th>
            <th className="pb-2 text-right" title="Positive = over-forecast (waste risk), negative = under-forecast (stockout risk)">Bias</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, m]) => (
            <tr key={label} className="border-b border-slate-50">
              <td className="py-2 font-semibold text-slate-700">{label}</td>
              <td className="py-2 text-right">{m ? num(m.mae) : 'not enough data'}</td>
              <td className="py-2 text-right">{m ? pct(m.wape) : '—'}</td>
              <td className="py-2 text-right">{m ? pct(m.bias_pct) : '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-xs text-slate-400 mt-2">
        Measured by forecasting the last {backtest.origins?.length || 4} weeks from past data only, {backtest.seasonal_naive?.n} item-days compared.
        {backtest.imputed_points ? ` ${backtest.imputed_points} of them were sold-out days scored against estimated demand.` : ''}
      </p>
      {backtest.tier_a?.points > 0 && (
        <p className="text-xs text-slate-600 mt-2">
          <span className="font-semibold">Top 20% Heroes:</span> the 75th-percentile forecast covered demand on{' '}
          <strong>{pct(backtest.tier_a.coverage_q75)}</strong> of days, against {pct(backtest.tier_a.coverage_median)} for a median forecast
          ({backtest.tier_a.items} item{backtest.tier_a.items === 1 ? '' : 's'}, {backtest.tier_a.points} item-days).
        </p>
      )}
    </div>
  );
}

function ItemCard({ item }) {
  const [open, setOpen] = useState(false);
  const s = SUFFICIENCY[item.data_sufficiency] || SUFFICIENCY.limited;
  const first = item.days.find((d) => !d.explanation?.closed) || item.days[0];
  const ex = first?.explanation || {};
  return (
    <div className="bg-white rounded-2xl border border-slate-200 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          <h3 className="font-black text-slate-900">{item.menu_item_name}</h3>
          <TierBadge tier={item.velocity_tier} />
          <GroupBadge group={item.substitution_group} />
          <span className={`text-xs font-bold px-2 py-0.5 rounded-full ${s.cls}`}>{s.label}</span>
        </div>
        <button onClick={() => setOpen((o) => !o)} className="text-xs font-semibold text-slate-500 hover:text-slate-800 flex items-center gap-1"
          aria-expanded={open}>
          Why these numbers {open ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
        </button>
      </div>

      <div className="mt-3 flex gap-2 overflow-x-auto pb-1">
        {item.days.map((d) => (
          <div key={d.date} className={`min-w-[84px] rounded-xl border px-2 py-2 text-center ${d.explanation?.closed ? 'bg-slate-50 border-slate-100' : 'border-slate-200'}`}>
            <p className="text-[11px] font-semibold text-slate-500">{dayLabel(d.date)}</p>
            {d.explanation?.closed ? (
              <p className="text-xs text-slate-400 mt-1">Closed</p>
            ) : (
              <>
                <p className="text-lg font-black text-slate-900">{Math.ceil(d.predicted_qty)}</p>
                <p className="text-[11px] text-slate-400">
                  {d.lower_qty !== null && d.lower_qty !== undefined ? `${Math.round(d.lower_qty)}–${Math.round(d.upper_qty)}` : 'no range'}
                </p>
                {d.baseline_qty !== undefined && Math.abs(d.predicted_qty - d.baseline_qty) >= 0.5 && (
                  <p className="text-[10px] text-slate-400" title="Model forecast before manager overrides">model {Math.ceil(d.baseline_qty)}</p>
                )}
                {d.explanation_tags?.filter((t) => !/^Stockouts filled/.test(t)).length > 0 && (
                  <div className="mt-1 flex justify-center">
                    <TagPills small tags={d.explanation_tags.filter((t) => !/^Stockouts filled/.test(t))} />
                  </div>
                )}
              </>
            )}
          </div>
        ))}
      </div>

      {ex.action && <p className="mt-3 text-sm font-semibold text-slate-800">{dayLabel(first.date)}: {ex.action}</p>}
      {item.imputed_days > 0 && (
        <p className="mt-1 text-xs text-sky-700">
          {item.imputed_days} sold-out day{item.imputed_days === 1 ? '' : 's'} in this item's history {item.imputed_days === 1 ? 'was' : 'were'} counted at estimated demand, not recorded sales.
        </p>
      )}

      {open && (
        <div className="mt-3 border-t border-slate-100 pt-3 grid gap-3 sm:grid-cols-2 text-sm">
          <div>
            <p className="text-xs font-bold text-slate-500 uppercase tracking-wider mb-1">Compared with</p>
            <ul className="text-slate-700 space-y-0.5">
              <li>Same day last week: <strong>{num(ex.comparison?.same_day_last_week, 0)}</strong></li>
              <li>Same weekday, 4-week average: <strong>{num(ex.comparison?.same_weekday_4w_avg)}</strong></li>
              <li>28-day daily average: <strong>{num(ex.comparison?.avg_28_day)}</strong></li>
            </ul>
          </div>
          <div>
            <p className="text-xs font-bold text-slate-500 uppercase tracking-wider mb-1">What's driving it</p>
            {ex.drivers?.length ? (
              <ul className="text-slate-700 list-disc list-inside space-y-0.5">{ex.drivers.map((d, i) => <li key={i}>{d}</li>)}</ul>
            ) : <p className="text-slate-500">No unusual factors for this day.</p>}
          </div>
          <div className="sm:col-span-2 text-slate-600">
            <p><span className="font-semibold">Uncertainty:</span> {ex.confidence}</p>
            <p><span className="font-semibold">Method:</span> {METHOD_LABEL[ex.method] || ex.method} · {item.history_days} days of history
              {item.quantile_alpha ? ` · forecast at the ${Math.round(item.quantile_alpha * 100)}th percentile of demand` : ''}</p>
            {Object.keys(item.daypart_share || {}).length > 1 && (
              <p><span className="font-semibold">Daypart split:</span> {Object.entries(item.daypart_share).map(([k, v]) => `${k.replace('_', ' ')} ${Math.round(v * 100)}%`).join(', ')}</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function Forecast() {
  const { locations, locationId, setLocationId, location, loading: locLoading } = useLocations();
  const [horizon, setHorizon] = useState(7);
  const [result, setResult] = useState(null);
  const [runs, setRuns] = useState([]);
  const [accuracy, setAccuracy] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const loadHistory = useCallback(async () => {
    if (!locationId) return;
    try {
      const [r, a] = await Promise.all([
        api.get(`/forecast/runs?location_id=${locationId}&limit=10`),
        api.get(`/forecast/accuracy?location_id=${locationId}&days=28`),
      ]);
      setRuns(r.data);
      setAccuracy(a.data);
    } catch (e) {
      setError(parseApiError(e, 'Could not load forecast history'));
    }
  }, [locationId]);

  useEffect(() => { setResult(null); loadHistory(); }, [loadHistory]);

  const generate = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await api.post('/forecast/generate', { location_id: locationId, horizon_days: horizon });
      setResult(res.data);
      loadHistory();
    } catch (e) {
      setError(parseApiError(e, 'Forecast failed'));
    } finally {
      setBusy(false);
    }
  };

  if (!locLoading && locations.length === 0) return <div className="max-w-5xl mx-auto py-4 px-4"><NoLocations /></div>;

  const latestRun = runs[0];
  const backtest = result?.backtest || latestRun?.metrics?.backtest;

  return (
    <div className="max-w-5xl mx-auto space-y-6 py-4 px-4">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-slate-900">Demand forecast</h1>
          <p className="text-slate-500 text-sm mt-1">
            Units of each menu item you're likely to sell{location ? ` at ${location.name}` : ''}, by day.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <LocationPicker locations={locations} locationId={locationId} setLocationId={setLocationId} />
          <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} aria-label="Forecast horizon"
            className="border border-slate-200 rounded-xl px-3 py-2 text-sm font-semibold focus:outline-none focus:border-orange-400">
            <option value={1}>Tomorrow</option>
            <option value={7}>Next 7 days</option>
            <option value={14}>Next 14 days</option>
            <option value={30}>Next 30 days</option>
          </select>
          <button onClick={generate} disabled={busy || !locationId}
            className="flex items-center gap-2 bg-orange-500 hover:bg-orange-600 disabled:opacity-50 text-white font-bold px-4 py-2 rounded-xl text-sm">
            <RefreshCw className={`w-4 h-4 ${busy ? 'animate-spin' : ''}`} />
            {busy ? 'Training & forecasting…' : 'Update forecast'}
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 p-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">
          <AlertCircle className="w-4 h-4" /> {error}
        </div>
      )}

      {result?.method === 'none' && (
        <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center">
          <p className="font-bold text-slate-800">No item sales yet for this location</p>
          <p className="text-sm text-slate-500 mt-1">Forecasts need sales by menu item. Import a POS item sales report to get started.</p>
          <Link to="/import" className="inline-block mt-4 px-5 py-2.5 bg-orange-500 text-white font-bold rounded-xl text-sm hover:bg-orange-600">Import item sales</Link>
        </div>
      )}

      {!result && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 text-sm text-slate-600">
          {latestRun
            ? <>Last forecast: model v{latestRun.version} ({METHOD_LABEL[latestRun.method] || latestRun.method}), {new Date(latestRun.created_at).toLocaleString('en-US')}. Click <strong>Update forecast</strong> to refresh with the latest sales.</>
            : <>Click <strong>Update forecast</strong> to train on this location's sales history. This takes a few seconds.</>}
        </div>
      )}

      {result && result.method !== 'none' && (
        <>
          <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-1 text-sm">
            <p className="font-bold text-slate-900">
              Model v{result.model_version}: {METHOD_LABEL[result.method] || result.method}
            </p>
            <p className="text-slate-600">{result.reason}</p>
            {result.horizon_note && <p className="text-amber-700">{result.horizon_note}</p>}
            {result.tier_counts && (
              <p className="text-slate-600">
                {result.tier_counts.A} Top 20% Hero{result.tier_counts.A === 1 ? '' : 'es'}, {result.tier_counts.B} Standard, {result.tier_counts.C} Slow Mover
                {result.method === 'xgboost' ? '. Heroes are forecast at the 75th percentile, the rest at the median.' : '.'}
                {result.imputed_cells > 0 && ` ${result.imputed_cells} sold-out item-dayparts were filled with estimated demand before training.`}
              </p>
            )}
            <p className="text-slate-400 text-xs">Not used (no data source connected): {result.features_not_used.join(', ').replace(/_/g, ' ')}.</p>
          </div>
          <div className="space-y-3">
            {result.items.map((it) => <ItemCard key={it.menu_item_name} item={it} />)}
          </div>
        </>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="bg-white rounded-2xl border border-slate-200 p-5">
          <h2 className="font-black text-slate-900 mb-3">Backtest accuracy</h2>
          <MetricsTable backtest={backtest} />
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5">
          <h2 className="font-black text-slate-900 mb-3">Forecast vs actual (last 28 days)</h2>
          {!accuracy || accuracy.compared_points === 0 ? (
            <p className="text-sm text-slate-500">{accuracy?.note || 'Loading…'}</p>
          ) : (
            <>
              <p className="text-sm text-slate-700 mb-3">
                Off by <strong>{pct(accuracy.overall.wape)}</strong> overall, bias <strong>{pct(accuracy.overall.bias_pct)}</strong>
                {accuracy.overall.bias_pct > 0.05 ? ' (over-forecasting: waste risk)' : accuracy.overall.bias_pct < -0.05 ? ' (under-forecasting: stockout risk)' : ''}.
              </p>
              <div className="max-h-56 overflow-y-auto">
                <table className="w-full text-sm">
                  <thead><tr className="text-xs font-bold text-slate-500 uppercase tracking-wider border-b border-slate-100">
                    <th className="pb-2 text-left">Day</th><th className="pb-2 text-right">Forecast</th><th className="pb-2 text-right">Actual</th>
                  </tr></thead>
                  <tbody>
                    {accuracy.by_day.slice(-14).reverse().map((d) => (
                      <tr key={d.date} className="border-b border-slate-50">
                        <td className="py-1.5">{dayLabel(d.date)}</td>
                        <td className="py-1.5 text-right">{Math.round(d.predicted)}</td>
                        <td className="py-1.5 text-right font-semibold">{Math.round(d.actual)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
