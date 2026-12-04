import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import QRCode from 'qrcode';
import { ArrowLeft, CircleCheck, QrCode, Smartphone } from 'lucide-react';
import { api, usePoll } from '../api.js';
import { clock, duration, money } from '../format.js';

const STEPS = ['Your space', 'Parking fee', 'Scan & pay', 'Done'];

function Steps({ at }) {
  return (
    <ol className="paysteps" aria-label="Payment steps">
      {STEPS.map((s, i) => <li key={s} className={i <= at ? 'on' : ''}>{i + 1}. {s}</li>)}
    </ol>
  );
}

/** Step 1: tap the space where your car is parked. */
function PickSpace({ onPick }) {
  const { data, error } = usePoll(api.publicLot, 2000);
  const cur = data?.currency || '₹';
  const parked = (data?.slots || []).filter((s) => s.session);
  return (
    <section className="card">
      <h2>Which space is your car in?</h2>
      <p className="muted" style={{ marginTop: -6 }}>The space name (A1, A2, …) is marked on the ground.</p>
      {error && !data && <div className="notice bad">Cannot reach the parking system: {error.message}</div>}
      <div className="paygrid">
        {(data?.slots || []).map((s) => (
          <button key={s.id} className={`paypick ${s.state}`} disabled={!s.session} onClick={() => onPick(s.session.event_id)}>
            <strong>{s.name}</strong>
            <span>{s.session ? `${duration(s.session.duration_s)} · ${money(s.session.due, cur)}` : s.state === 'vacant' ? 'Empty' : '…'}</span>
          </button>
        ))}
      </div>
      {data && parked.length === 0 && <div className="empty">No cars are parked right now.</div>}
    </section>
  );
}

/** Step 2: live fee for the chosen session. */
function FeeCard({ eventId, onBack, onPay, busy, problem }) {
  const { data: b, error } = usePoll(() => api.publicSession(eventId), 2000, [eventId]);
  if (error && !b) return <div className="notice bad">{error.message}</div>;
  if (!b) return <div className="empty">Loading…</div>;
  const cur = b.currency;
  const left = b.exit_by ? Math.max(0, Math.round((b.exit_by - Date.now() / 1000) / 60)) : null;
  return (
    <section className="card">
      <div className="payhead">
        <h2>Space {b.slot_name}</h2>
        <button className="btn small" onClick={onBack}><ArrowLeft size={15} aria-hidden="true" />Change space</button>
      </div>
      <div className="ticketgrid">
        <div><span>Ticket</span><strong className="num">{b.ticket}</strong></div>
        <div><span>Parked at</span><strong className="num">{clock(b.entry_ts)}</strong></div>
        <div><span>{b.active ? 'Parked for' : 'Stayed'}</span><strong className="num">{duration(b.duration_s)}</strong></div>
        <div><span>Fee so far</span><strong className="num">{money(b.fee, cur)}</strong></div>
        <div><span>Already paid</span><strong className="num">{money(b.paid, cur)}</strong></div>
      </div>
      {b.due > 0 && b.payment_state !== 'pending' && (
        <div className="duebox">
          <div><span>Amount to pay now</span><strong className="num">{money(b.due, cur)}</strong></div>
          <button className="btn primary big" disabled={busy} onClick={() => onPay(b.event_id)}><QrCode size={18} aria-hidden="true" />Pay {money(b.due, cur)}</button>
        </div>
      )}
      {b.payment_state === 'pending' && (
        <div className="duebox">
          <div><span>Your payment is waiting for confirmation</span><strong className="num">{money(b.due, cur)}</strong></div>
          <button className="btn primary big" onClick={() => onPay(b.event_id)}>Show status</button>
        </div>
      )}
      {b.payment_state === 'paid' && (
        <div className="notice good"><CircleCheck size={18} /><span>Paid.{left != null && <> Please leave within <strong>{left} min</strong>; after that the extra time is charged.</>}{' '}
          {b.receipt_no && <Link to={`/receipt/${b.receipt_no}`}>View receipt</Link>}</span></div>
      )}
      {b.payment_state === 'free' && <div className="notice info"><span>No fee yet. Short stays inside the free minutes cost nothing.</span></div>}
      {problem && <div className="notice bad">{problem}</div>}
      <p className="hint">The fee is calculated automatically from the moment the camera saw your car park. It keeps counting until you pay.</p>
    </section>
  );
}

/** Step 3: UPI QR with the exact amount. */
function QrCard({ pay, onBack, onClaimed }) {
  const [svg, setSvg] = useState('');
  const [utr, setUtr] = useState('');
  const [problem, setProblem] = useState('');
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    QRCode.toString(pay.upi_link, { type: 'svg', margin: 2, errorCorrectionLevel: 'M' }).then(setSvg);
  }, [pay.upi_link]);
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(id); }, []);
  const left = pay.expires ? Math.max(0, Math.round(pay.expires - now / 1000)) : 0;
  const manual = pay.mode === 'manual';
  const claim = async () => {
    setProblem('');
    try { onClaimed(await api.claimPayment(pay.id, utr)); } catch (e) { setProblem(e.message); }
  };
  return (
    <section className="card">
      <div className="payhead">
        <h2>Scan to pay <span className="amount">{money(pay.amount, pay.currency)}</span></h2>
        <button className="btn small" onClick={onBack}><ArrowLeft size={15} aria-hidden="true" />Back</button>
      </div>
      <div className="qrlayout">
        <div className="qrbox">
          <div className="qr" dangerouslySetInnerHTML={{ __html: svg }} />
          {!pay.upi_configured && <div className="qrstamp">DEMO QR</div>}
          <a className="btn block" href={pay.upi_link}><Smartphone size={16} aria-hidden="true" />Open UPI app (on this phone)</a>
        </div>
        <div className="stack">
          <ol className="howto">
            <li>Open <strong>GPay, PhonePe, Paytm, BHIM</strong> or any UPI app.</li>
            <li>Scan the QR code. <strong>{money(pay.amount, pay.currency)}</strong> is filled in for you.</li>
            <li>Complete the payment, then tap <strong>I have paid</strong>.</li>
          </ol>
          <dl className="kv">
            <dt>Pay to</dt><dd>{pay.payee_name}</dd>
            <dt>UPI ID</dt><dd className="num">{pay.upi_id}</dd>
            <dt>Space / ticket</dt><dd>{pay.slot_name} · {pay.ticket}</dd>
            <dt>Reference</dt><dd className="num">{pay.reference}</dd>
            <dt>QR valid for</dt><dd className="num">{left ? `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}` : 'expired, go back'}</dd>
          </dl>
          <div className="field">
            <label htmlFor="utr">UPI transaction ID (UTR) {manual ? '' : <span className="muted">(optional in demo mode)</span>}</label>
            <input id="utr" className="input num" inputMode="numeric" maxLength={30} placeholder="12-digit number shown in your UPI app"
                   value={utr} onChange={(e) => { setUtr(e.target.value); setProblem(''); }} />
          </div>
          {problem && <div className="notice bad" role="alert">{problem}</div>}
          <button className="btn primary block" disabled={!left} onClick={claim}>I have paid</button>
          {!manual && <div className="notice"><span><strong>Demo mode:</strong> the payment is accepted without checking. The admin can switch to manual checking in Manage Parking → UPI payment.</span></div>}
        </div>
      </div>
    </section>
  );
}

function Waiting({ pay, onDone, onRejected }) {
  usePoll(async () => {
    const p = await api.payment(pay.id);
    if (p.status === 'paid') onDone(p);
    if (p.status === 'rejected') onRejected();
    return p;
  }, 2000, [pay.id]);
  return (
    <section className="card center">
      <div className="spinner" aria-hidden="true" />
      <h2>Waiting for confirmation…</h2>
      <p className="muted">The parking attendant is checking your UPI payment of <strong>{money(pay.amount, pay.currency)}</strong> (UTR <span className="num">{pay.utr}</span>). This page updates by itself.</p>
    </section>
  );
}

function Done({ pay }) {
  return (
    <section className="card center">
      <div className="bigtick" aria-hidden="true"><CircleCheck size={44} /></div>
      <h2>Payment successful</h2>
      <p className="muted">{money(pay.amount, pay.currency)} paid for space <strong>{pay.slot_name}</strong> (ticket {pay.ticket}).<br />
        Receipt number <strong className="num">{pay.receipt_no}</strong>. Please leave within the time shown on your ticket.</p>
      <div className="actions" style={{ justifyContent: 'center' }}>
        <Link className="btn primary" to={`/receipt/${pay.receipt_no}`}>View receipt</Link>
        <Link className="btn" to="/pay">Pay for another space</Link>
      </div>
    </section>
  );
}

export default function PayParking() {
  const [params, setParams] = useSearchParams();
  const eventId = params.get('ticket') ? Number(params.get('ticket')) : null;
  const [pay, setPay] = useState(null);
  const [view, setView] = useState('fee');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  useEffect(() => { setPay(null); setView('fee'); setProblem(''); }, [eventId]);

  const start = async (id) => {
    setBusy(true); setProblem('');
    try {
      const p = await api.startPayment(id);
      setPay(p);
      setView(p.status === 'pending' ? 'wait' : p.status === 'paid' ? 'done' : 'qr');
    } catch (e) { setProblem(e.message); }
    setBusy(false);
  };

  let at = 0, body;
  if (!eventId) body = <PickSpace onPick={(id) => setParams({ ticket: id })} />;
  else if (view === 'qr' && pay) { at = 2; body = <QrCard pay={pay} onBack={() => setView('fee')} onClaimed={(p) => { setPay(p); setView(p.status === 'paid' ? 'done' : 'wait'); }} />; }
  else if (view === 'wait' && pay) { at = 2; body = <Waiting pay={pay} onDone={(p) => { setPay(p); setView('done'); }} onRejected={() => { setView('fee'); setProblem('The attendant could not find this payment. Check your UPI app and try again, or pay at the counter.'); }} />; }
  else if (view === 'done' && pay) { at = 3; body = <Done pay={pay} />; }
  else { at = 1; body = <FeeCard eventId={eventId} busy={busy} problem={problem} onBack={() => setParams({})} onPay={start} />; }

  return (
    <div className="paypage">
      <div className="pagehead"><div><h1>Pay Parking Fee</h1><p className="sub">Find your space, see the fee and pay by UPI. No account needed.</p></div></div>
      <Steps at={at} />
      {body}
    </div>
  );
}
