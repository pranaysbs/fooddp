import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/api';

const LABEL = { trial: 'Free trial', active: 'Active', past_due: 'Renewal due', cancelling: 'Ends at period end', expired: 'Ended', none: 'No plan' };

/** Compact plan status for the dashboard. All plan changes and payments happen on /plans. */
export default function SubscriptionCard() {
  const [st, setSt] = useState(null);
  useEffect(() => { api.get('/billing/status').then((r) => setSt(r.data)).catch(() => {}); }, []);
  if (!st) return null;

  const name = st.plan_code ? st.plan_code[0].toUpperCase() + st.plan_code.slice(1) : '';
  const until = st.state === 'trial' ? st.trial_end : st.current_period_end;
  const days = until ? Math.max(0, Math.ceil((new Date(until) - Date.now()) / 864e5)) : null;
  const warn = ['past_due', 'expired'].includes(st.state) || (st.state === 'trial' && days !== null && days <= 3);

  return (
    <div className={`rounded-2xl border p-4 flex flex-wrap items-center justify-between gap-3 ${warn ? 'bg-amber-50 border-amber-200' : 'bg-white border-stone-200'}`}>
      <div>
        <p className="font-black text-stone-900">{LABEL[st.state] || st.state}{name && st.state !== 'trial' ? ` · ${name}` : ''}</p>
        <p className="text-sm text-stone-500">
          {st.state === 'trial' && days !== null && `${days} day${days === 1 ? '' : 's'} left · all features included`}
          {['active', 'cancelling'].includes(st.state) && days !== null && `Paid through ${new Date(until).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })}`}
          {st.state === 'past_due' && 'Your paid period ended. Renew to keep access.'}
          {st.state === 'expired' && 'Choose a plan to keep using FoodSavo.'}
          {st.open_request?.status === 'submitted' && ' · Payment under review'}
        </p>
      </div>
      <Link to="/plans" className="bg-orange-500 hover:bg-orange-600 text-white font-bold px-4 py-2 rounded-xl text-sm">
        {st.state === 'trial' || st.state === 'expired' ? 'Choose a plan' : 'Plans & billing'}
      </Link>
    </div>
  );
}
