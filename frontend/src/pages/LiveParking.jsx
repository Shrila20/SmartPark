import { useStatus } from '../status.jsx';
import CameraPill from '../components/CameraPill.jsx';
import { clock, duration } from '../format.js';

const LABEL = { vacant: 'Free', occupied: 'Occupied', unknown: 'Checking' };

export default function LiveParking() {
  const { data: st, error } = useStatus();
  if (!st) return <div className="empty">{error ? 'Cannot reach the monitor.' : 'Loading…'}</div>;
  const { summary: sum } = st;
  return (
    <>
      <div className="pagehead">
        <div><h1>Live Parking</h1><p className="sub">A space turns red when a car enters and green when it leaves.</p></div>
        <div className="meta"><CameraPill /><span className="num">Updated {clock(sum.updated_at)}</span></div>
      </div>
      <div className="live">
        <div className="video">
          <img src="/api/stream" alt="Live camera view with parking spaces outlined in red and green" />
          <span className="tag">Live</span>
        </div>
        <section className="card" aria-label="Parking slot status">
          <div className="totals" role="status" aria-live="polite">
            <div className="total free"><div className="v num">{sum.available}</div><div className="l">Available</div></div>
            <div className="total busy"><div className="v num">{sum.occupied}</div><div className="l">Occupied</div></div>
          </div>
          <h2>Parking slots</h2>
          {st.slots.length ? (
            <div className="slots" style={{ marginTop: 10 }}>
              {st.slots.map((s) => (
                <div key={s.id} className={`slot ${s.state}`}>
                  <b>{s.name}</b><span>{LABEL[s.state]}</span>
                  <small className="num">{s.state === 'occupied' ? duration(s.duration_s) : ' '}</small>
                </div>
              ))}
            </div>
          ) : <div className="empty">No spaces are set up yet.</div>}
        </section>
      </div>
    </>
  );
}
