import React, { useCallback, useEffect, useState } from 'react';
import { Check, Copy, ExternalLink } from 'lucide-react';
import { api, parseApiError } from '../api/api';
import { Card, ErrorBox, PageHeader, Spinner, btn, btnGhost, fmtDate, input, usd } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { getMarket } from '../utils/market';

const FEATURE_LABELS = {
  forecasting: 'Item-level demand forecasts', prep: 'Daily prep lists', inventory: 'Inventory & stock counts',
  purchasing: 'Purchase recommendations', waste: 'Waste tracking', csv_import: 'CSV / Excel import', roi: 'ROI dashboard',
  pos_integration: 'POS sync', multi_location_dashboard: 'Franchise HQ dashboard', regions: 'Regions',
  roi_reports: 'Monthly ROI reports', custom_integrations: 'Custom integrations', priority_support: 'Priority support',
};
const STATE_LABEL = {
  trial: 'Free trial', active: 'Active', past_due: 'Renewal due', cancelling: 'Ends at period end', expired: 'Ended', none: 'No plan',
};
const REQ_STATUS = {
  awaiting_payment: ['Waiting for your payment', 'bg-amber-100 text-amber-800'],
  submitted: ['Payment reported. We are checking it', 'bg-blue-100 text-blue-800'],
  confirmed: ['Confirmed', 'bg-green-100 text-green-800'],
  rejected: ['Not confirmed', 'bg-red-100 text-red-800'],
  cancelled: ['Cancelled', 'bg-slate-100 text-slate-600'],
  expired: ['Expired', 'bg-slate-100 text-slate-600'],
};

function CopyButton({ text }) {
  const [done, setDone] = useState(false);
  return (
    <button type="button" className="inline-flex items-center gap-1 text-xs font-semibold text-orange-600"
      onClick={() => navigator.clipboard?.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1500); })}>
      <Copy className="w-3.5 h-3.5" /> {done ? 'Copied' : 'Copy'}
    </button>
  );
}

function PayPanel({ req, paypalEmail, onChange }) {
  const upi = req.method === 'upi';
  const [txn, setTxn] = useState('');
  const [payer, setPayer] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const act = async (fn) => { setBusy(true); setErr(''); try { await fn(); onChange(); } catch (e) { setErr(parseApiError(e, 'Something went wrong')); } finally { setBusy(false); } };
  const [label, cls] = REQ_STATUS[req.status] || [req.status, 'bg-slate-100'];

  return (
    <Card title={`Payment ${req.reference}`} action={<span className={`text-xs font-bold px-2 py-0.5 rounded-full ${cls}`}>{label}</span>}>
      <ErrorBox message={err} />
      <p className="text-sm text-slate-700">
        {req.plan_code[0].toUpperCase() + req.plan_code.slice(1)} · {req.locations} location{req.locations > 1 ? 's' : ''} ·
        {req.interval === 'month' ? ' monthly' : ' annual'} — <strong>{usd(req.amount, 2)} {req.currency}</strong>
      </p>

      {req.status === 'awaiting_payment' && (
        <>
          {upi ? (
            <ol className="mt-3 space-y-3 text-sm text-slate-700 list-decimal list-inside">
              <li>
                Pay exactly <strong>{usd(req.amount, 2)}</strong> by UPI to <strong className="font-mono">{req.upi_id}</strong> <CopyButton text={req.upi_id || ''} />
                {req.upi_url && (
                  <a href={req.upi_url} className={`${btn} ml-2`}>Open UPI app</a>
                )}
                <span className="block text-slate-500 mt-1">The button works on a phone with a UPI app (GPay, PhonePe, Paytm, BHIM). On a computer, pay from your phone using the UPI ID.</span>
              </li>
              <li>In the UPI note or remark, write <strong className="font-mono">{req.reference}</strong> <CopyButton text={req.reference} /></li>
              <li>
                After paying, enter the <strong>12-digit UPI reference (UTR)</strong> from your payment receipt:
                <div className="flex flex-wrap gap-2 mt-2">
                  <input className={`${input} font-mono`} inputMode="numeric" placeholder="e.g. 426188371029" value={txn} onChange={(e) => setTxn(e.target.value)} aria-label="UPI reference (UTR)" />
                  <button className={btn} disabled={busy || txn.replace(/\D/g, '').length !== 12}
                    onClick={() => act(() => api.post(`/billing/payment-requests/${req.id}/submit`, { transaction_id: txn }))}>
                    I've paid
                  </button>
                </div>
              </li>
            </ol>
          ) : (
          <ol className="mt-3 space-y-3 text-sm text-slate-700 list-decimal list-inside">
            <li>
              Send exactly <strong>{usd(req.amount, 2)}</strong> with PayPal.
              {req.paypal_url && (
                <a href={req.paypal_url} target="_blank" rel="noopener noreferrer" className={`${btn} ml-2`}>
                  Pay with PayPal <ExternalLink className="w-4 h-4" />
                </a>
              )}
              {paypalEmail && <span className="block text-slate-500 mt-1">Or send to <strong>{paypalEmail}</strong> <CopyButton text={paypalEmail} /></span>}
            </li>
            <li>In the PayPal note, write <strong className="font-mono">{req.reference}</strong> <CopyButton text={req.reference} /></li>
            <li>
              After paying, enter the <strong>transaction ID</strong> from your PayPal receipt:
              <div className="flex flex-wrap gap-2 mt-2">
                <input className={`${input} font-mono`} placeholder="e.g. 8AB12345CD6789012" value={txn} onChange={(e) => setTxn(e.target.value)} aria-label="PayPal transaction ID" />
                <input className={input} type="email" placeholder="PayPal email you paid from (optional)" value={payer} onChange={(e) => setPayer(e.target.value)} aria-label="Payer email" />
                <button className={btn} disabled={busy || txn.trim().length < 10}
                  onClick={() => act(() => api.post(`/billing/payment-requests/${req.id}/submit`, { transaction_id: txn, payer_email: payer || null }))}>
                  I've paid
                </button>
              </div>
            </li>
          </ol>
          )}
          <p className="text-xs text-slate-400 mt-3">
            This request expires {fmtDate(req.expires_at)}.{' '}
            <button className="underline" disabled={busy} onClick={() => act(() => api.post(`/billing/payment-requests/${req.id}/cancel`))}>Cancel it</button>
          </p>
        </>
      )}
      {req.status === 'submitted' && (
        <p className="text-sm text-slate-600 mt-2">
          You reported {upi ? 'UPI reference' : 'PayPal transaction'} <span className="font-mono">{req.transaction_id}</span>. We confirm payments by hand,
          usually within one business day, and email you when it's done. Your current access continues meanwhile.
        </p>
      )}
    </Card>
  );
}

export default function Plans() {
  const { user } = useAuth();
  const canBill = ['owner', 'admin'].includes(user?.role);
  const [catalog, setCatalog] = useState(null);
  const [status, setStatus] = useState(null);
  const [requests, setRequests] = useState([]);
  const [history, setHistory] = useState([]);
  const [interval, setInterval] = useState('month');
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(() => {
    Promise.all([api.get('/billing/plans', { params: { market: getMarket() } }), api.get('/billing/status')])
      .then(([c, s]) => { setCatalog(c.data); setStatus(s.data); })
      .catch((e) => setError(parseApiError(e, 'Could not load billing')));
    if (canBill) {
      api.get('/billing/history').then((r) => setHistory(r.data)).catch(() => {});
      api.get('/billing/payment-requests').then((r) => setRequests(r.data)).catch(() => {});
    }
  }, [canBill]);
  useEffect(() => { load(); }, [load]);

  const choose = async (plan_code) => {
    setBusy(plan_code); setError('');
    try {
      await api.post('/billing/payment-requests', { plan_code, interval, locations: Math.max(status.locations_in_use, 1) });
      load();
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (e) { setError(parseApiError(e, 'Could not start the payment')); } finally { setBusy(''); }
  };
  const toggleCancel = async (cancel) => {
    if (cancel && !window.confirm('Stop renewing? You keep access until the end of the paid period.')) return;
    try { await api.post(cancel ? '/billing/cancel' : '/billing/resume'); load(); } catch (e) { setError(parseApiError(e, 'Could not update')); }
  };

  if (!catalog || !status) return <div className="max-w-5xl mx-auto py-4 px-4"><ErrorBox message={error} />{!error && <Spinner />}</div>;
  const paid = ['active', 'past_due', 'cancelling'].includes(status.state);
  const open = status.open_request;
  const pm = catalog.payment_method;
  const past = requests.filter((r) => !['awaiting_payment', 'submitted'].includes(r.status) && r.status !== 'confirmed').slice(0, 5);

  return (
    <div className="max-w-5xl mx-auto space-y-5 py-4 px-4">
      <PageHeader title="Plans & billing" subtitle={`Priced per location. Paid with ${catalog.market === 'IN' ? 'UPI' : 'PayPal'}; we confirm each payment and email you.`} />
      {catalog.pilot_mode && (
        <div className="p-3 rounded-xl bg-blue-50 border border-blue-200 text-sm text-blue-800">
          <strong>Pilot program:</strong> payments aren't open yet, so nothing is due. Your account keeps full trial access while we onboard you.
        </div>
      )}
      <ErrorBox message={error} />

      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
          <div>
            <p className="font-black text-slate-900 text-lg">
              {STATE_LABEL[status.state] || status.state}{status.plan_code ? ` · ${status.plan_code[0].toUpperCase()}${status.plan_code.slice(1)}` : ''}
            </p>
            <p className="text-slate-500">
              {status.state === 'trial' && status.trial_end ? `Trial ends ${fmtDate(status.trial_end)}. ` : ''}
              {paid && status.current_period_end ? `Paid through ${fmtDate(status.current_period_end)}. ` : ''}
              {status.locations_in_use} of {status.max_locations >= 10000 ? 'unlimited' : status.max_locations} location(s) used.
            </p>
            {status.state === 'past_due' && (
              <p className="text-red-600 font-semibold mt-1">Your paid period ended. Renew by {fmtDate(status.grace_ends)} to keep access.</p>
            )}
            {status.state === 'cancelling' && <p className="text-slate-600 mt-1">Renewal is off. Access ends {fmtDate(status.current_period_end)}.</p>}
          </div>
          {user?.role === 'owner' && paid && (
            status.cancel_at_period_end
              ? <button className={btnGhost} onClick={() => toggleCancel(false)}>Keep my plan</button>
              : <button className={btnGhost} onClick={() => toggleCancel(true)}>Cancel at period end</button>
          )}
        </div>
      </Card>

      {open && canBill && <PayPanel req={open} paypalEmail={pm?.paypal_email} onChange={load} />}

      <div className="flex gap-2" role="radiogroup" aria-label="Billing interval">
        {[['month', 'Monthly'], ['year', 'Annual (2 months free)']].map(([k, l]) => (
          <button key={k} role="radio" aria-checked={interval === k} onClick={() => setInterval(k)}
            className={`px-4 py-2 rounded-xl text-sm font-bold border ${interval === k ? 'bg-slate-900 text-white border-slate-900' : 'border-slate-200 text-slate-600'}`}>{l}</button>
        ))}
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {catalog.plans.map((p) => {
          const price = interval === 'month' ? p.price_per_location_month : p.price_per_location_year;
          const current = status.plan_code === p.code && paid;
          const qty = Math.max(status.locations_in_use, 1);
          return (
            <div key={p.code} className={`bg-white rounded-2xl border-2 p-5 flex flex-col ${p.code === 'growth' ? 'border-orange-400' : 'border-slate-200'}`}>
              <p className="font-black text-slate-900 text-lg">{p.name}</p>
              <p className="text-sm text-slate-500 mt-1 min-h-[40px]">{p.description}</p>
              <p className="mt-3">
                {p.custom_pricing ? <span className="text-2xl font-black">Custom</span> : (
                  <><span className="text-3xl font-black">{usd(price)}</span><span className="text-sm text-slate-500"> /location/{interval === 'month' ? 'mo' : 'yr'}</span></>
                )}
              </p>
              {!p.custom_pricing && qty > 1 && <p className="text-xs text-slate-500">{usd(price * qty)} for your {qty} locations</p>}
              <ul className="mt-4 space-y-1.5 text-sm text-slate-700 flex-1">
                {p.features.filter((f) => !(catalog.market === 'IN' && f === 'pos_integration')).map((f) => <li key={f} className="flex gap-2"><Check className="w-4 h-4 text-green-600 flex-shrink-0 mt-0.5" />{FEATURE_LABELS[f] || f}</li>)}
              </ul>
              <div className="mt-5">
                {p.custom_pricing ? (
                  <a className={`${btnGhost} w-full`} href="mailto:sales@foodsavo.com?subject=FoodSavo%20Enterprise">Talk to sales</a>
                ) : !canBill ? (
                  <p className="text-center text-xs text-slate-500">Ask your account owner to change plans.</p>
                ) : catalog.pilot_mode ? (
                  <p className="text-center text-xs text-slate-500">Available when billing opens</p>
                ) : open?.status === 'submitted' ? (
                  <p className="text-center text-xs text-slate-500">{current ? 'Your current plan · ' : ''}Payment under review</p>
                ) : (
                  <button className={`${current ? btnGhost : btn} w-full`} disabled={busy === p.code} onClick={() => choose(p.code)}>
                    {busy === p.code ? 'Preparing…' : current ? 'Renew' : `Choose ${p.name}`}
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {canBill && (
        <Card title="Payments">
          {history.length === 0 && past.length === 0 ? <p className="text-sm text-slate-500">No payments yet.</p> : (
            <table className="w-full text-sm"><tbody>
              {history.map((h) => (
                <tr key={h.reference} className="border-b border-slate-50">
                  <td className="py-2">{fmtDate(h.date)}</td><td className="py-2 font-mono text-xs">{h.reference}</td>
                  <td className="py-2 capitalize">{h.plan} · {h.interval}</td>
                  <td className="py-2 font-semibold text-green-700">Paid</td>
                  <td className="py-2 text-right font-bold">{usd(h.amount, 2)}</td>
                </tr>
              ))}
              {past.map((r) => (
                <tr key={r.id} className="border-b border-slate-50 text-slate-500">
                  <td className="py-2">{fmtDate(r.created_at)}</td><td className="py-2 font-mono text-xs">{r.reference}</td>
                  <td className="py-2 capitalize">{r.plan_code} · {r.interval}</td>
                  <td className="py-2">{(REQ_STATUS[r.status] || [r.status])[0]}{r.review_note ? `: ${r.review_note}` : ''}</td>
                  <td className="py-2 text-right">{usd(r.amount, 2)}</td>
                </tr>
              ))}
            </tbody></table>
          )}
        </Card>
      )}
    </div>
  );
}
