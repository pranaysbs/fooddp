import React from 'react';
import { AlertCircle } from 'lucide-react';

import { fmtDateLocal, money } from '../utils/market';

// Money and dates follow the signed-in organization's market (US: $ and US dates; India: ₹ with lakh grouping).
// `usd` is the long-standing name used across pages; it formats in the organization's own currency.
export const usd = (v, digits = 0) => money(v, digits);
export { money };
export const pct = (v, d = 1) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(d)}%`);
export const fmtDate = (iso) => fmtDateLocal(iso);

export function PageHeader({ title, subtitle, children }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-black text-slate-900">{title}</h1>
        {subtitle && <p className="text-slate-500 text-sm mt-1">{subtitle}</p>}
      </div>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </div>
  );
}

export function Card({ title, children, className = '', action }) {
  return (
    <section className={`bg-white rounded-2xl border border-slate-200 p-5 ${className}`}>
      {(title || action) && (
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          {title && <h2 className="font-black text-slate-900">{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function Stat({ label, value, sub, tone = 'slate' }) {
  const tones = { slate: 'text-slate-900', green: 'text-green-700', red: 'text-red-600', orange: 'text-orange-600' };
  return (
    <div className="bg-white rounded-2xl border border-slate-200 p-4 min-w-0">
      <p className="text-xs font-bold text-slate-500 uppercase tracking-wider">{label}</p>
      <p className={`text-xl sm:text-2xl font-black mt-1 whitespace-nowrap tabular-nums ${tones[tone]}`}>{value}</p>
      {sub && <p className="text-xs text-slate-500 mt-0.5">{sub}</p>}
    </div>
  );
}

export function ErrorBox({ message }) {
  if (!message) return null;
  return (
    <div role="alert" className="flex items-center gap-2 p-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">
      <AlertCircle className="w-4 h-4 flex-shrink-0" /> {message}
    </div>
  );
}

export function Spinner() {
  return (
    <div className="flex justify-center items-center min-h-40" aria-label="Loading">
      <div className="w-8 h-8 border-4 border-orange-200 border-t-orange-500 rounded-full animate-spin" />
    </div>
  );
}

export function Empty({ title, children }) {
  return (
    <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center">
      <p className="font-bold text-slate-800">{title}</p>
      {children && <div className="text-sm text-slate-500 mt-1">{children}</div>}
    </div>
  );
}

export const btn = 'inline-flex items-center justify-center gap-2 bg-orange-500 hover:bg-orange-600 disabled:opacity-50 text-white font-bold px-4 py-2 rounded-xl text-sm';
export const btnGhost = 'inline-flex items-center justify-center gap-2 border border-slate-200 hover:bg-slate-50 text-slate-700 font-semibold px-4 py-2 rounded-xl text-sm';
export const input = 'border border-slate-200 rounded-xl px-3 py-2 text-sm bg-white focus:outline-none focus:border-orange-400 focus:ring-2 focus:ring-orange-100';

// Velocity tier per location (trailing 28 days): A = top 20% of items, B = next 50%, C = bottom 30%.
const TIER_STYLE = {
  A: { cls: 'bg-orange-100 text-orange-800 border-orange-200', label: 'Top 20% Hero',
       title: 'Tier A: top 20% of items by units in the last 28 days. Forecast at the 75th percentile so it runs out less often.' },
  B: { cls: 'bg-slate-100 text-slate-700 border-slate-200', label: 'Standard',
       title: 'Tier B: the middle 50% of items by units in the last 28 days. Forecast at the median.' },
  C: { cls: 'bg-slate-50 text-slate-500 border-slate-200', label: 'Slow Mover',
       title: 'Tier C: bottom 30% of items by units in the last 28 days. Forecast at the median.' },
};

export function TierBadge({ tier, className = '' }) {
  const t = TIER_STYLE[tier];
  if (!t) return null;
  return (
    <span title={t.title} className={`text-xs font-bold px-2 py-0.5 rounded-full border whitespace-nowrap ${t.cls} ${className}`}>
      {t.label}
    </span>
  );
}

export function GroupBadge({ group, className = '' }) {
  if (!group) return null;
  return (
    <span title="Substitution group: a promo on one item in this group lowers the forecast for the others"
      className={`text-xs font-semibold px-2 py-0.5 rounded-full border border-indigo-200 bg-indigo-50 text-indigo-700 whitespace-nowrap ${className}`}>
      Group: {group.replace(/-/g, ' ')}
    </span>
  );
}

// Explanation tags: model tags (promos, group promos, filled stockouts) and manager overrides
const tagTone = (t) => {
  if (/^Stockouts filled/.test(t)) return 'bg-sky-50 text-sky-700 border-sky-200';
  if (/^Group promo/.test(t)) return 'bg-indigo-50 text-indigo-700 border-indigo-200';
  if (/Intraday Spike|Viral/i.test(t)) return 'bg-rose-50 text-rose-700 border-rose-200';
  return 'bg-amber-50 text-amber-800 border-amber-200';
};

export function TagPills({ tags, small = false }) {
  if (!tags?.length) return null;
  return (
    <div className="flex flex-wrap gap-1">
      {tags.map((t) => (
        <span key={t} className={`${small ? 'text-[10px] px-1.5' : 'text-xs px-2'} font-semibold py-0.5 rounded-full border ${tagTone(t)}`}>{t}</span>
      ))}
    </div>
  );
}
