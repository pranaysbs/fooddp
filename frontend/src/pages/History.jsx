import React, { useEffect, useState } from 'react';
import { getMealHistory } from '../api/api';
import DemandTrendChart from '../components/DemandTrendChart';
import QuickTipsBar from '../components/QuickTipsBar';
import { formatWeight, weightUnit } from '../utils/market';

const MEAL_ICON = { breakfast: '🥞', lunch: '🌞', dinner: '🌙' };

export default function History() {
  const [logs, setLogs]     = useState([]);
  const [days, setDays]     = useState(30);
  const [filter, setFilter] = useState('all');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    getMealHistory(days)
      .then(r => setLogs(r.data))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [days]);

  const filtered = filter === 'all' ? logs : logs.filter(l => l.meal_type === filter);

  // Summary stats (now in lbs, threshold 33 lbs)
  const totalWasteLbs = logs.reduce((s, l) => s + (l.total_waste_lbs ?? 0), 0);
  const highWasteDays = logs.filter(l => ((l.total_waste_lbs ?? 0)) > 33).length;
  const withAccuracy = logs.filter(l => l.predicted_count && l.actual_count);
  const avgAccuracy  = withAccuracy.length
    ? (withAccuracy.reduce((s, l) => s + (1 - Math.abs(l.actual_count - l.predicted_count) / l.actual_count), 0) / withAccuracy.length * 100).toFixed(1)
    : null;

  const tips = [
    { icon: '📅', title: 'Pattern Recognition', desc: 'Look for weekly patterns in demand trends' },
    { icon: '🎯', title: 'High Accuracy Days', desc: 'Identify when predictions were most accurate' },
    { icon: '🗑️', title: 'Waste Spikes', desc: 'Find high waste days and adjust prep quantities' },
    { icon: '📊', title: 'Trend Analysis', desc: 'Compare meal types to optimize menu strategy' },
  ];

  return (
    <div className="space-y-7">

      <QuickTipsBar title="💡 History Tips" tips={tips} />

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-black text-stone-900">
            Demand <span className="text-brand-500">History</span>
          </h1>
          <p className="text-stone-500 text-base sm:text-sm mt-1">Past consumption records, prediction accuracy, and waste tracking</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <select
            value={days}
            onChange={e => setDays(parseInt(e.target.value, 10))}
            className="border border-stone-200 text-stone-700 bg-white rounded-xl px-3 py-2 text-base sm:text-sm font-semibold focus:outline-none focus:border-brand-500"
          >
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
            <option value={365}>Last 365 days</option>
          </select>
          <select
            value={filter}
            onChange={e => setFilter(e.target.value)}
            className="border border-stone-200 text-stone-700 bg-white rounded-xl px-3 py-2 text-base sm:text-sm font-semibold focus:outline-none focus:border-brand-500"
          >
            <option value="all">All meals</option>
            <option value="breakfast">Breakfast</option>
            <option value="lunch">Lunch</option>
            <option value="dinner">Dinner</option>
          </select>
        </div>
      </div>

      {/* Summary stats */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm">
          <p className="text-sm sm:text-xs font-black uppercase tracking-widest text-stone-400 mb-1">Records</p>
          <p className="text-4xl sm:text-3xl font-black text-stone-900">{filtered.length}</p>
        </div>
        <div className="bg-green-50 rounded-2xl border border-green-100 p-5 shadow-sm">
          <p className="text-sm sm:text-xs font-black uppercase tracking-widest text-stone-400 mb-1">Avg Accuracy</p>
          <p className="text-4xl sm:text-3xl font-black text-green-600">{avgAccuracy ? `${avgAccuracy}%` : '-'}</p>
        </div>
        <div className="bg-white rounded-2xl border border-stone-200 p-5 shadow-sm">
          <p className="text-sm sm:text-xs font-black uppercase tracking-widest text-stone-400 mb-1">Total Waste</p>
          <p className="text-4xl sm:text-3xl font-black text-brand-500">{formatWeight(totalWasteLbs)}</p>
        </div>
        <div className="bg-red-50 rounded-2xl border border-red-100 p-5 shadow-sm">
          <p className="text-sm sm:text-xs font-black uppercase tracking-widest text-stone-400 mb-1">High Waste Days</p>
          <p className="text-4xl sm:text-3xl font-black text-red-500">{highWasteDays}</p>
        </div>
      </div>

      {/* Chart */}
      {logs.length > 0 && (
        <div className="bg-white rounded-2xl border border-stone-200 p-6 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-black text-stone-900 text-base sm:text-sm flex items-center gap-2">
              📈 Demand Trend - Predicted vs Actual
            </h3>
            <div className="flex flex-wrap gap-2">
              {['breakfast','lunch','dinner'].map(m => (
                <button
                  key={m}
                  onClick={() => setFilter(filter === m ? 'all' : m)}
                  className={`px-3 py-1 rounded-full text-sm sm:text-xs font-bold border transition-all capitalize ${
                    filter === m
                      ? 'bg-brand-500 text-white border-brand-500'
                      : 'border-stone-200 text-stone-600 hover:bg-stone-50'
                  }`}
                >
                  {MEAL_ICON[m]} {m.charAt(0).toUpperCase() + m.slice(1)}
                </button>
              ))}
            </div>
          </div>
          <DemandTrendChart data={filtered} />
        </div>
      )}

      {/* Table */}
      <div className="bg-white rounded-2xl border border-stone-200 shadow-sm overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center h-32">
            <span className="text-brand-500 font-bold animate-pulse">Loading records…</span>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-stone-50 border-b border-stone-200">
                <tr>
                  {['Date','Meal','Predicted','Actual','Accuracy',`Waste (${weightUnit()})`,'Menu'].map(h => (
                    <th key={h} className={`px-4 py-3 text-xs sm:text-[11px] font-black uppercase tracking-widest text-stone-400 ${h === 'Date' || h === 'Meal' || h === 'Menu' ? 'text-left' : 'text-right'}`}>
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filtered.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="text-center text-stone-400 py-10 font-semibold text-base sm:text-sm">
                      No records found for this period.
                    </td>
                  </tr>
                ) : (
                  filtered.map(log => {
                    const hasComp = log.predicted_count != null && log.actual_count != null;
                    const errPct  = hasComp ? Math.abs((log.actual_count - log.predicted_count) / log.actual_count * 100) : null;
                    const accColor = errPct == null ? 'text-stone-300' : errPct < 5 ? 'text-green-600' : errPct < 15 ? 'text-yellow-500' : 'text-red-500';
                    const wasteLbs = (log.total_waste_lbs ?? 0);
                    const wasteColor = wasteLbs > 33 ? 'text-red-500' : wasteLbs > 17.6 ? 'text-yellow-500' : 'text-green-600';

                    return (
                      <tr key={log.id} className="border-t border-stone-100 hover:bg-stone-50 transition-colors">
                        <td className="px-4 py-3 text-stone-700 font-semibold whitespace-nowrap text-sm">{log.date}</td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span className="mr-1">{MEAL_ICON[log.meal_type] ?? '🍽️'}</span>
                          <span className="capitalize font-semibold text-stone-700 text-sm">{log.meal_type}</span>
                        </td>
                        <td className="px-4 py-3 text-right text-stone-500 font-semibold text-sm">{log.predicted_count ?? '-'}</td>
                        <td className="px-4 py-3 text-right font-black text-stone-900 text-sm">{log.actual_count ?? '-'}</td>
                        <td className={`px-4 py-3 text-right text-sm font-bold ${accColor}`}>
                          {errPct != null ? `${(100 - errPct).toFixed(1)}%` : '-'}
                        </td>
                        <td className={`px-4 py-3 text-right font-black text-sm ${wasteColor}`}>
                          {log.total_waste_lbs != null ? formatWeight(wasteLbs) : '-'}
                        </td>
                        <td className="px-4 py-3 text-stone-500 font-semibold text-sm">{log.menu_item ?? '-'}</td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {filtered.length > 0 && (
        <p className="text-sm sm:text-xs text-stone-400 text-right font-semibold">
          Showing {filtered.length} records · Waste: 🟢 {'<'}{formatWeight(17.6)} · 🟡 {formatWeight(17.6)}–{formatWeight(33)} · 🔴 {'>'}{formatWeight(33)}
        </p>
      )}
    </div>
  );
}
