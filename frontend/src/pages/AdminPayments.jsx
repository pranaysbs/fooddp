import React, { useCallback, useEffect, useState } from 'react';
import { api, parseApiError } from '../api/api';
import { Card, Empty, ErrorBox, PageHeader, Spinner, btn, btnGhost, fmtDate, input } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { moneyIn } from '../utils/market';

function RequestRow({ r, onDone }) {
  const upi = r.method === 'upi';
  const cur = r.currency || 'USD';          // each request is shown in its own currency (US and Indian accounts)
  const [txn, setTxn] = useState(r.transaction_id || '');
  const [received, setReceived] = useState(String(r.amount));
  const [mismatch, setMismatch] = useState(false);
  const [reason, setReason] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const open = ['awaiting_payment', 'submitted', 'expired'].includes(r.status);

  const act = async (path, body) => {
    setBusy(true); setErr('');
    try { await api.post(`/billing/admin/payment-requests/${r.id}/${path}`, body); onDone(); }
    catch (e) { setErr(parseApiError(e, 'Action failed')); } finally { setBusy(false); }
  };

  return (
    <div className="border border-slate-200 rounded-2xl p-4 space-y-2">
      <div className="flex flex-wrap justify-between gap-2">
        <div>
          <p className="font-black text-slate-900">{r.organization_name} <span className="font-mono text-sm text-slate-500">{r.reference}</span></p>
          <p className="text-sm text-slate-600">
            {r.plan_code} · {r.interval} · {r.locations} location(s) · due <strong>{moneyIn(r.amount, cur)}</strong> {upi ? 'via UPI' : 'via PayPal'} · requested by {r.requested_by}
          </p>
          <p className="text-xs text-slate-400">
            Created {fmtDate(r.created_at)}{r.submitted_at ? ` · reported paid ${new Date(r.submitted_at).toLocaleString('en-US')}` : ''}
            {r.payer_email ? ` · payer ${r.payer_email}` : ''}{r.customer_note ? ` · "${r.customer_note}"` : ''}
          </p>
        </div>
        <span className="text-xs font-bold px-2 py-0.5 rounded-full bg-slate-100 h-fit">{r.status.replace('_', ' ')}</span>
      </div>
      <ErrorBox message={err} />
      {open ? (
        <div className="flex flex-wrap items-end gap-2 text-sm">
          <label className="flex flex-col gap-1">{upi ? 'UPI reference (UTR)' : 'PayPal transaction ID'}
            <input className={`${input} font-mono`} value={txn} onChange={(e) => setTxn(e.target.value)} /></label>
          <label className="flex flex-col gap-1">Amount received ({cur})
            <input type="number" step="0.01" className={`${input} w-32`} value={received} onChange={(e) => setReceived(e.target.value)} /></label>
          <label className="flex items-center gap-1 text-xs pb-2"><input type="checkbox" checked={mismatch} onChange={(e) => setMismatch(e.target.checked)} /> accept different amount</label>
          <button className={btn} disabled={busy || !txn}
            onClick={() => window.confirm(`Confirm ${moneyIn(Number(received), cur)} from ${r.organization_name}? This activates their plan.`) &&
              act('confirm', { transaction_id: txn, amount_received: Number(received), allow_amount_mismatch: mismatch })}>
            Confirm payment
          </button>
          {r.status !== 'expired' && (<>
            <input className={input} placeholder="Reason for rejecting" value={reason} onChange={(e) => setReason(e.target.value)} />
            <button className={btnGhost} disabled={busy || reason.trim().length < 3} onClick={() => act('reject', { reason })}>Reject</button>
          </>)}
        </div>
      ) : (
        <p className="text-sm text-slate-500">
          {r.status === 'confirmed' ? `Confirmed ${fmtDate(r.reviewed_at)} · ref ${r.transaction_id} · paid through ${fmtDate(r.period_end)}` : r.review_note}
        </p>
      )}
    </div>
  );
}

export default function AdminPayments() {
  const { user } = useAuth();
  const [status, setStatus] = useState('submitted');
  const [rows, setRows] = useState(null);
  const [accounts, setAccounts] = useState([]);
  const [error, setError] = useState('');

  const load = useCallback(() => {
    setError('');
    api.get(`/billing/admin/payment-requests?status=${status}`).then((r) => setRows(r.data)).catch((e) => setError(parseApiError(e, 'Not available')));
    api.get('/billing/admin/accounts').then((r) => setAccounts(r.data)).catch(() => {});
  }, [status]);
  useEffect(() => { load(); }, [load]);

  if (user && !user.is_platform_admin) return <div className="max-w-4xl mx-auto py-4 px-4"><Empty title="Not found" /></div>;

  return (
    <div className="max-w-5xl mx-auto space-y-5 py-4 px-4">
      <PageHeader title="Payment confirmations" subtitle="Check each payment in PayPal (US accounts) or your bank/UPI app (Indian accounts): the amount and the reference in the note must match before you confirm.">
        <select className={input} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status filter">
          <option value="submitted">Reported paid</option><option value="awaiting_payment">Waiting for payment</option>
          <option value="confirmed">Confirmed</option><option value="rejected">Rejected</option>
          <option value="expired">Expired</option><option value="all">All</option>
        </select>
      </PageHeader>
      <ErrorBox message={error} />
      {!rows ? <Spinner /> : rows.length === 0 ? <Empty title="Nothing here" /> : (
        <div className="space-y-3">{rows.map((r) => <RequestRow key={r.id} r={r} onDone={load} />)}</div>
      )}

      <Card title="Paid accounts and renewals">
        {accounts.length === 0 ? <p className="text-sm text-slate-500">No paid accounts yet.</p> : (
          <table className="w-full text-sm"><tbody>{accounts.map((a) => (
            <tr key={a.organization_id} className="border-b border-slate-50">
              <td className="py-2 font-semibold">{a.organization_name}</td>
              <td className="py-2">{a.plan_code} · {a.interval} · {a.locations} loc</td>
              <td className={`py-2 font-semibold ${a.state === 'past_due' ? 'text-red-600' : a.state === 'expired' ? 'text-slate-400' : 'text-slate-700'}`}>{a.state.replace('_', ' ')}</td>
              <td className="py-2 text-right">{a.cancel_at_period_end ? 'ends' : 'renew by'} {fmtDate(a.current_period_end)}</td>
            </tr>))}</tbody></table>
        )}
      </Card>
    </div>
  );
}
