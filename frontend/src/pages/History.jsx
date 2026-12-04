import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Download, X } from 'lucide-react';
import { api, usePoll } from '../api.js';
import { useAuth } from '../auth.jsx';
import { dateTime, duration, money } from '../format.js';

const PAGE = 12;
const PAY = { paid: ['Paid', 'ok'], unpaid: ['Due', 'bad'], pending: ['Checking', 'warn'], free: ['Free', ''] };

export default function History() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const q = params.get('q') || '';
  const [slot, setSlot] = useState('');
  const [status, setStatus] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [q, slot, status, from, to]);

  const filters = { q, slot, status, from, to };
  const { data: slots } = usePoll(api.slots, 60000);
  const { data: list, error } = usePoll(() => api.history({ ...filters, page, page_size: PAGE }), 4000, [q, slot, status, from, to, page]);
  const { data: stats } = usePoll(() => api.stats('all'), 8000);

  const currency = list?.currency || stats?.currency || '₹';
  const pages = list ? Math.max(1, Math.ceil(list.total / PAGE)) : 1;
  const bad = from && to && from > to;

  return (
    <>
      <div className="pagehead">
        <div><h1>Parking History</h1><p className="sub">Every car's entry and exit, taken from the camera.</p></div>
        {user.role === 'admin' && (
          <a className="btn" href={api.historyCsvUrl(filters)}><Download size={16} aria-hidden="true" />Download CSV report</a>
        )}
      </div>

      <div className="statrow">
        <div className="tile"><div className="v num">{stats?.sessions ?? '–'}</div><div className="l">Total sessions</div></div>
        <div className="tile"><div className="v num">{stats?.active ?? '–'}</div><div className="l">Parked now</div></div>
        <div className="tile"><div className="v num">{duration(stats?.avg_duration_s)}</div><div className="l">Average stay</div></div>
        {user.role === 'admin' && <div className="tile"><div className="v num">{money(stats?.revenue, currency)}</div><div className="l">Fees recorded</div></div>}
      </div>

      <section className="card">
        <div className="filters">
          {q && (
            <span className="pill blue">Search: {q}
              <button className="btn small" style={{ padding: '0 4px', border: 0 }} aria-label="Clear search" onClick={() => setParams({})}><X size={14} /></button>
            </span>
          )}
          <select className="select" value={slot} onChange={(e) => setSlot(e.target.value)} aria-label="Filter by parking slot">
            <option value="">All parking slots</option>
            {(slots || []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <select className="select" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status">
            <option value="">Parked and left</option>
            <option value="active">Still parked</option>
            <option value="completed">Already left</option>
          </select>
          <label>From <input className="input" type="date" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} /></label>
          <label>To <input className="input" type="date" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} /></label>
          {(slot || status || from || to) && (
            <button className="btn small" onClick={() => { setSlot(''); setStatus(''); setFrom(''); setTo(''); }}>Clear filters</button>
          )}
        </div>
        {bad && <div className="notice bad">The “From” date must not be after the “To” date.</div>}
        {error && !list ? <div className="notice bad">Could not load history: {error.message}</div> : null}
        <div className="tablewrap">
          <table>
            <thead><tr><th>Slot</th><th>Ticket</th><th>Entry Time</th><th>Exit Time</th><th className="r">Duration</th><th className="r">Fee</th><th>Payment</th><th>Status</th></tr></thead>
            <tbody>
              {(list?.items || []).map((e) => (
                <tr key={e.id}>
                  <td><strong>{e.slot_name}</strong></td>
                  <td className="num muted">{e.ticket}</td>
                  <td className="num">{dateTime(e.entry_ts)}</td>
                  <td className="num">{e.exit_ts ? dateTime(e.exit_ts) : 'Ongoing'}</td>
                  <td className="r num">{e.status === 'active' ? 'Active' : duration(e.duration_s)}</td>
                  <td className="r num">{money(e.fee, currency)}{e.status === 'active' ? ' so far' : ''}</td>
                  <td><span className={`pill ${PAY[e.payment_state]?.[1] || ''}`}>{PAY[e.payment_state]?.[0] || e.payment_state}{e.payment_state === 'unpaid' ? ` ${money(e.due, currency)}` : ''}</span></td>
                  <td><span className={`pill ${e.status === 'active' ? 'warn' : ''}`}>{e.status === 'active' ? 'Parked' : 'Left'}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {list && list.items.length === 0 && <div className="empty">No records match yet.</div>}
        <div className="pager">
          <span className="muted num">{list ? `${list.total} record${list.total === 1 ? '' : 's'}` : ''}</span>
          <span style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <button className="btn small" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
            <span className="num">Page {page} of {pages}</span>
            <button className="btn small" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
          </span>
        </div>
      </section>
    </>
  );
}
