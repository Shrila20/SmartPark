import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Banknote, Check, X } from 'lucide-react';
import { api, usePoll } from '../api.js';
import { clock, dateTime, duration, money } from '../format.js';

const STATE = { unpaid: ['Unpaid', 'bad'], pending: ['Waiting for you', 'warn'], paid: ['Paid', 'ok'], free: ['Free time', ''] };
const METHOD = { upi: 'UPI', demo: 'UPI (demo)', cash: 'Cash' };

export default function Payments() {
  const { data: d, error, reload } = usePoll(api.payments, 2000);
  const [msg, setMsg] = useState(null);
  const cur = d?.currency || '₹';

  const act = async (fn, ok, question) => {
    if (question && !window.confirm(question)) return;
    try { await fn(); setMsg({ ok: true, text: ok }); } catch (e) { setMsg({ ok: false, text: e.message }); }
    reload();
  };

  return (
    <>
      <div className="pagehead">
        <div><h1>Payments</h1><p className="sub">UPI payments from drivers, cash, and cars that left without paying.</p></div>
        <div className="meta">
          <span className={`pill ${d?.mode === 'manual' ? 'blue' : 'warn'}`}>{d?.mode === 'manual' ? 'Manual check: you confirm each UPI payment' : 'Demo mode: payments are accepted automatically'}</span>
          <Link className="btn small" to="/manage?tab=payment">Change</Link>
        </div>
      </div>
      {error && !d && <div className="notice bad">Could not load payments: {error.message}</div>}
      {msg && <div className={`notice ${msg.ok ? 'good' : 'bad'}`} role="status">{msg.text}</div>}

      <div className="statrow">
        <div className="tile"><div className="v num">{money(d?.collected_today, cur)}</div><div className="l">Collected today</div></div>
        <div className="tile"><div className="v num">{d?.payments_today ?? '–'}</div><div className="l">Payments today</div></div>
        <div className="tile"><div className="v num" style={{ color: d?.pending?.length ? 'var(--warn)' : undefined }}>{d?.pending?.length ?? '–'}</div><div className="l">Waiting for confirmation</div></div>
        <div className="tile"><div className="v num" style={{ color: d?.unpaid_total ? 'var(--busy)' : undefined }}>{money(d?.unpaid_total, cur)}</div><div className="l">Left without paying today</div></div>
      </div>

      <section className={`card ${d?.pending?.length ? 'attention' : ''}`} style={{ marginBottom: 16 }}>
        <h2>Waiting for confirmation</h2>
        <p className="hint" style={{ marginTop: -6 }}>Open your UPI app, check that the amount with this UTR / reference arrived, then confirm.</p>
        <div className="tablewrap">
          <table>
            <thead><tr><th>Space</th><th>Ticket</th><th className="r">Amount</th><th>UTR</th><th>Reference</th><th>Requested</th><th /></tr></thead>
            <tbody>
              {(d?.pending || []).map((p) => (
                <tr key={p.id}>
                  <td><strong>{p.slot_name}</strong></td><td className="num">{p.ticket}</td>
                  <td className="r num"><strong>{money(p.amount, cur)}</strong></td><td className="num">{p.utr}</td>
                  <td className="num">{p.reference}</td><td className="num">{clock(p.created)}</td>
                  <td className="r nowrap">
                    <button className="btn small primary" onClick={() => act(() => api.confirmPayment(p.id), `Payment for ${p.slot_name} confirmed.`)}><Check size={14} aria-hidden="true" />Confirm</button>{' '}
                    <button className="btn small danger" onClick={() => act(() => api.rejectPayment(p.id), 'Payment rejected.', 'Reject this payment? The driver will be asked to pay again.')}><X size={14} aria-hidden="true" />Reject</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {d && d.pending.length === 0 && <div className="empty">Nothing to confirm.</div>}
      </section>

      <div className="twocol">
        <section className="card">
          <h2>Parked now</h2>
          <div className="tablewrap">
            <table>
              <thead><tr><th>Space</th><th>Since</th><th className="r">Time</th><th className="r">Fee</th><th>Payment</th><th /></tr></thead>
              <tbody>
                {(d?.parked || []).map((b) => <BillRow key={b.event_id} b={b} cur={cur} act={act} />)}
              </tbody>
            </table>
          </div>
          {d && d.parked.length === 0 && <div className="empty">No cars parked.</div>}
        </section>
        <section className="card">
          <h2>Left without paying (today)</h2>
          <div className="tablewrap">
            <table>
              <thead><tr><th>Space</th><th>Left at</th><th className="r">Time</th><th className="r">Due</th><th /></tr></thead>
              <tbody>
                {(d?.unpaid_left || []).map((b) => (
                  <tr key={b.event_id}>
                    <td><strong>{b.slot_name}</strong> <span className="muted num">{b.ticket}</span></td>
                    <td className="num">{clock(b.exit_ts)}</td><td className="r num">{duration(b.duration_s)}</td>
                    <td className="r num">{money(b.due, cur)}</td>
                    <td className="r"><button className="btn small" onClick={() => act(() => api.cashPayment(b.event_id), 'Cash payment recorded.', `Record ${money(b.due, cur)} collected in cash?`)}><Banknote size={14} aria-hidden="true" />Cash</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {d && d.unpaid_left.length === 0 && <div className="empty">Everyone paid.</div>}
        </section>
      </div>

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Recent payments</h2>
        <div className="tablewrap">
          <table>
            <thead><tr><th>Receipt</th><th>Space</th><th>Ticket</th><th className="r">Amount</th><th>Method</th><th>UTR</th><th>Time</th><th>Status</th></tr></thead>
            <tbody>
              {(d?.recent || []).map((p) => (
                <tr key={p.id}>
                  <td className="num">{p.receipt_no ? <Link to={`/receipt/${p.receipt_no}`}>{p.receipt_no}</Link> : '—'}</td>
                  <td><strong>{p.slot_name}</strong></td><td className="num">{p.ticket}</td>
                  <td className="r num">{money(p.amount, cur)}</td><td>{METHOD[p.method] || p.method}</td>
                  <td className="num">{p.utr || '—'}</td><td className="num">{dateTime(p.paid_at || p.created)}</td>
                  <td><span className={`pill ${p.status === 'paid' ? 'ok' : p.status === 'pending' ? 'warn' : 'bad'}`}>{p.status === 'paid' ? 'Paid' : p.status === 'pending' ? 'Waiting' : 'Rejected'}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {d && d.recent.length === 0 && <div className="empty">No payments yet.</div>}
      </section>
    </>
  );
}

function BillRow({ b, cur, act }) {
  const [label, cls] = STATE[b.payment_state] || [b.payment_state, ''];
  return (
    <tr>
      <td><strong>{b.slot_name}</strong> <span className="muted num">{b.ticket}</span></td>
      <td className="num">{clock(b.entry_ts)}</td><td className="r num">{duration(b.duration_s)}</td>
      <td className="r num">{money(b.fee, cur)}</td>
      <td><span className={`pill ${cls}`}>{label}</span></td>
      <td className="r">{b.due > 0 && <button className="btn small" onClick={() => act(() => api.cashPayment(b.event_id), 'Cash payment recorded.', `Record ${money(b.due, cur)} collected in cash?`)}><Banknote size={14} aria-hidden="true" />Cash</button>}</td>
    </tr>
  );
}
