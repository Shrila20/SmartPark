import { Link } from 'react-router-dom';
import { useAuth } from '../auth.jsx';
import { useStatus } from '../status.jsx';
import ParkingMap from '../components/ParkingMap.jsx';

export default function FindParking() {
  const { user } = useAuth();
  const { data: st, error } = useStatus();
  if (!st) return <div className="empty">{error ? 'Cannot reach the monitor.' : 'Loading…'}</div>;
  const { summary: sum, nearest, free_ranked: ranked } = st;
  const res = st.camera.resolution || [16, 9];
  const full = sum.total > 0 && sum.unknown === 0 && sum.available === 0;

  return (
    <>
      <div className="pagehead">
        <div><h1>Find Your Parking Space</h1><p className="sub">Live from the camera, so this is always up to date.</p></div>
        <span className={`pill ${full ? 'bad' : 'ok'}`}><i className="dot" />{sum.available} of {sum.total} spaces available</span>
      </div>
      {!st.entrance_set && sum.available > 0 && (
        <div className="notice info"><span>The parking entrance has not been marked yet, so the first free space is shown.{' '}
          {user.role === 'admin' ? <Link to="/manage">Mark the entrance in Manage Parking.</Link> : 'An administrator can mark it.'}</span></div>
      )}
      <div className="find">
        <section>
          <div className="map"><ParkingMap slots={st.slots} entrance={st.entrance} nearestId={nearest?.id} aspect={res[0] / res[1]} /></div>
          <div className="legend" aria-hidden="true">
            <span><i style={{ background: '#3fbf7a' }} />Free</span>
            <span><i style={{ background: '#e5604f' }} />Occupied</span>
            <span><i style={{ background: '#ffd24a' }} />Nearest free space</span>
            <span><i style={{ background: '#2166dd', borderRadius: 99 }} />Entrance</span>
          </div>
        </section>
        <div className="stack">
          <section className="nearest" role="status" aria-live="polite">
            <div className="cap">Nearest Available Parking</div>
            {nearest ? (
              <>
                <div className="big">{nearest.name}</div>
                <span className="pill"><i className="dot" style={{ background: '#fff' }} />Available</span>
                <p className="cap" style={{ marginTop: 12 }}>{st.entrance_set ? 'Nearest free slot from the parking entrance.' : 'First free slot.'}</p>
              </>
            ) : (
              <>
                <div className="big" style={{ fontSize: 64 }}>{full ? 'FULL' : '–'}</div>
                <p className="cap">{full ? 'No free spaces right now.' : 'Waiting for the camera to measure the spaces.'}</p>
              </>
            )}
          </section>
          {ranked.length > 1 && (
            <section className="card">
              <h2>Other free spaces</h2>
              <ul className="ranked">
                {ranked.slice(1).map((r, i) => <li key={r.id}><strong>{r.name}</strong><span className="muted">#{i + 2} nearest</span></li>)}
              </ul>
            </section>
          )}
        </div>
      </div>
    </>
  );
}
