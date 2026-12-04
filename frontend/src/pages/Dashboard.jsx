import { Link } from 'react-router-dom';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Car, CircleParking, Gauge, SquareParking, TriangleAlert, CircleAlert } from 'lucide-react';
import { api, usePoll } from '../api.js';
import { useAuth } from '../auth.jsx';
import { useStatus } from '../status.jsx';
import CameraPill from '../components/CameraPill.jsx';
import { clock, dateTime, duration, money } from '../format.js';

const tip = { background: '#fff', border: '1px solid #dce4f0', borderRadius: 8 };

export default function Dashboard() {
  const { user } = useAuth();
  const { data: st, error } = useStatus();
  const { data: occ } = usePoll(() => api.occupancy(24), 30000);
  const { data: recent } = usePoll(() => api.history({ page_size: 7 }), 4000);
  const currency = recent?.currency || '₹';

  if (!st) return <div className="empty">{error ? 'Cannot reach the monitor. Is the program running?' : 'Loading…'}</div>;
  const { summary: sum, camera, reference } = st;
  const isAdmin = user.role === 'admin';
  const full = sum.total > 0 && sum.unknown === 0 && sum.available === 0;
  const chart = (occ || []).map((r) => ({ t: r.ts, pct: Math.round(r.avg_pct) }));
  const needsSetup = st.slots.length === 0 || !reference.captured;

  return (
    <>
      <div className="pagehead">
        <div>
          <h1>Dashboard</h1>
          <p className="sub">Welcome back, {user.name.split(' ')[0]}. Here is the parking lot right now.</p>
        </div>
        <div className="meta"><CameraPill /><span className="num">Updated {clock(sum.updated_at)}</span></div>
      </div>

      {full && <div className="notice" role="alert"><TriangleAlert size={18} /><span><strong>Parking is full!</strong> Every space is taken right now.</span></div>}
      {camera.state === 'disconnected' && (
        <div className="notice bad" role="alert"><CircleAlert size={18} /><span>Camera disconnected{camera.error ? ` (${camera.error})` : ''}. Counts update again once it reconnects.</span></div>
      )}
      {needsSetup && (
        <div className="notice info">
          <span>{st.slots.length === 0 ? 'No parking spaces are defined yet. ' : 'No empty-lot photo yet. '}
            {isAdmin ? <><Link to="/manage">Open Manage Parking</Link> to finish setup.</> : 'Ask an administrator to finish setup.'}</span>
        </div>
      )}

      <section className="stats" aria-label="Summary">
        <div className="card stat"><span className="ico"><SquareParking size={24} /></span><div><div className="v num">{sum.total}</div><div className="l">Total Spaces</div></div></div>
        <div className="card stat free"><span className="ico"><CircleParking size={24} /></span><div><div className="v num">{sum.available}</div><div className="l">Available Spaces</div></div></div>
        <div className="card stat busy"><span className="ico"><Car size={24} /></span><div><div className="v num">{sum.occupied}</div><div className="l">Occupied Spaces</div></div></div>
        <div className="card stat"><span className="ico"><Gauge size={24} /></span><div><div className="v num">{sum.occupancy_pct}%</div><div className="l">Occupancy Rate</div><div className="bar"><i style={{ width: `${sum.occupancy_pct}%` }} /></div></div></div>
      </section>

      <div className="grid2">
        <section className="card">
          <h2>Parking occupancy, last 24 hours</h2>
          <div className="chart">
            {chart.length > 1 ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chart} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
                  <CartesianGrid stroke="#dce4f0" vertical={false} />
                  <XAxis dataKey="t" tickFormatter={(t) => new Date(t * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} stroke="#53627a" tick={{ fontSize: 12 }} minTickGap={40} />
                  <YAxis domain={[0, 100]} unit="%" stroke="#53627a" tick={{ fontSize: 12 }} />
                  <Tooltip labelFormatter={(t) => dateTime(t)} formatter={(v) => [`${v}%`, 'Occupied']} contentStyle={tip} />
                  <Area type="monotone" dataKey="pct" stroke="#1a56c4" strokeWidth={2} fill="#1a56c4" fillOpacity={0.15} isAnimationActive={false} />
                </AreaChart>
              </ResponsiveContainer>
            ) : <div className="empty">The chart fills in as the monitor collects readings.</div>}
          </div>
        </section>

        <div className="stack">
          <section className="card">
            <h2>Camera connection</h2>
            <dl className="kv">
              <dt>Status</dt><dd><CameraPill /></dd>
              <dt>Source</dt><dd>{camera.source || '–'}</dd>
              <dt>Picture</dt><dd className="num">{camera.resolution ? `${camera.resolution[0]}×${camera.resolution[1]} at ${camera.fps} fps` : '–'}</dd>
              <dt>Empty-lot photo</dt><dd>{reference.captured ? 'Saved' : 'Not captured'}</dd>
            </dl>
          </section>
          <section className="card">
            <h2>Parking status</h2>
            {full ? <span className="pill bad"><i className="dot" />Parking is full</span>
              : sum.total === 0 ? <span className="pill warn"><i className="dot" />Not set up</span>
              : <span className="pill ok"><i className="dot" />{sum.available} space{sum.available === 1 ? '' : 's'} free</span>}
            {sum.available > 0 && st.nearest && <p className="muted" style={{ marginTop: 10 }}>Nearest free: <strong>{st.nearest.name}</strong>. <Link to="/find">Find parking</Link></p>}
          </section>
        </div>
      </div>

      <section className="card">
        <h2>Recent parking activity</h2>
        {recent?.items?.length ? (
          <ul className="feed">
            {recent.items.map((e) => (
              <li key={e.id}>
                <span className="n">{e.slot_name}</span>
                <span>{e.status === 'active' ? `Parked since ${clock(e.entry_ts)}` : `Left at ${clock(e.exit_ts)} after ${duration(e.duration_s)}`}</span>
                <span className="num muted">{money(e.fee, currency)}</span>
              </li>
            ))}
          </ul>
        ) : <div className="empty">No cars logged yet.</div>}
        <div className="actions"><Link className="btn small" to="/history">Open parking history</Link></div>
      </section>
    </>
  );
}
