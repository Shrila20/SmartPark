import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Printer } from 'lucide-react';
import { api } from '../api.js';
import { dateTime, duration, money } from '../format.js';

const METHOD = { upi: 'UPI', demo: 'UPI (demo mode)', cash: 'Cash' };

export default function Receipt() {
  const { no } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => { api.receipt(no).then(setData).catch((e) => setError(e.message)); }, [no]);
  if (error) return <div className="notice bad">{error}</div>;
  if (!data) return <div className="empty">Loading…</div>;
  const { payment: p, session: s } = data;
  return (
    <div className="receiptpage">
      <article className="card receipt">
        <header>
          <div className="brand"><span className="pmark" aria-hidden="true">P</span>SmartPark<small>Parking receipt</small></div>
          <div className="paidstamp">PAID</div>
        </header>
        <table className="rtable">
          <tbody>
            <tr><th>Receipt no.</th><td className="num">{p.receipt_no}</td></tr>
            <tr><th>Ticket</th><td className="num">{s.ticket}</td></tr>
            <tr><th>Parking space</th><td><strong>{s.slot_name}</strong></td></tr>
            <tr><th>Entry</th><td className="num">{dateTime(s.entry_ts)}</td></tr>
            <tr><th>Exit</th><td className="num">{s.exit_ts ? dateTime(s.exit_ts) : 'Still parked'}</td></tr>
            <tr><th>Parked for</th><td className="num">{duration(s.duration_s)}</td></tr>
            <tr><th>Paid at</th><td className="num">{dateTime(p.paid_at)}</td></tr>
            <tr><th>Payment method</th><td>{METHOD[p.method] || p.method}</td></tr>
            {p.utr && <tr><th>UPI transaction ID</th><td className="num">{p.utr}</td></tr>}
            <tr className="total"><th>Amount paid</th><td className="num">{money(p.amount, p.currency)}</td></tr>
          </tbody>
        </table>
        <div className="actions noprint">
          <button className="btn primary" onClick={() => window.print()}><Printer size={16} aria-hidden="true" />Print / save as PDF</button>
          <Link className="btn" to="/pay">Back</Link>
        </div>
      </article>
    </div>
  );
}
