import { useEffect, useState } from 'react';
import { Trash2 } from 'lucide-react';
import { api, usePoll } from '../api.js';
import { useAuth } from '../auth.jsx';
import { useStatus } from '../status.jsx';
import { dateTime } from '../format.js';

function Msg({ m }) {
  return m ? <span className={m.ok ? 'pill ok' : 'pill bad'} role="status">{m.text}</span> : null;
}

function Profile() {
  const { user, setUser } = useAuth();
  const [name, setName] = useState(user.name);
  const [m, setM] = useState(null);
  const save = async (e) => {
    e.preventDefault();
    try { setUser((await api.updateProfile(name)).user); setM({ ok: true, text: 'Saved.' }); }
    catch (err) { setM({ ok: false, text: err.message }); }
  };
  return (
    <section className="card">
      <h2>My profile</h2>
      <form onSubmit={save} className="formgrid">
        <div className="field"><label htmlFor="pn">Full name</label><input id="pn" className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} required /></div>
        <div className="field"><label htmlFor="pe">Email address</label><input id="pe" className="input" value={user.email} disabled /></div>
        <div className="field"><label>Role</label><span className="pill blue" style={{ alignSelf: 'flex-start', textTransform: 'capitalize' }}>{user.role}</span></div>
        <div className="actions" style={{ gridColumn: '1 / -1', marginTop: 0 }}><button className="btn primary">Save profile</button><Msg m={m} /></div>
      </form>
    </section>
  );
}

function Password() {
  const { setUser } = useAuth();
  const [f, setF] = useState({ current: '', next: '', again: '' });
  const [m, setM] = useState(null);
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }));
  const save = async (e) => {
    e.preventDefault();
    if (f.next !== f.again) return setM({ ok: false, text: 'The new passwords do not match.' });
    try {
      setUser((await api.changePassword(f.current, f.next)).user);
      setF({ current: '', next: '', again: '' });
      setM({ ok: true, text: 'Password changed.' });
    } catch (err) { setM({ ok: false, text: err.message }); }
  };
  return (
    <section className="card">
      <h2>Change password</h2>
      <form onSubmit={save} className="formgrid">
        <div className="field"><label htmlFor="cp">Current password</label><input id="cp" className="input" type="password" autoComplete="current-password" value={f.current} onChange={set('current')} required /></div>
        <div className="field"><label htmlFor="np">New password</label><input id="np" className="input" type="password" autoComplete="new-password" value={f.next} onChange={set('next')} required minLength={8} /><span className="hint">At least 8 characters, with a letter and a number.</span></div>
        <div className="field"><label htmlFor="ap">Repeat new password</label><input id="ap" className="input" type="password" autoComplete="new-password" value={f.again} onChange={set('again')} required /></div>
        <div className="actions" style={{ gridColumn: '1 / -1', marginTop: 0 }}><button className="btn primary">Change password</button><Msg m={m} /></div>
      </form>
    </section>
  );
}

function Users() {
  const { user } = useAuth();
  const { data, reload } = usePoll(api.users, 15000);
  const [m, setM] = useState(null);
  const [resetting, setResetting] = useState(null);
  const [pw, setPw] = useState('');
  const run = async (fn, ok) => {
    try { await fn(); setM({ ok: true, text: ok }); reload(); setResetting(null); setPw(''); }
    catch (e) { setM({ ok: false, text: e.message }); }
  };
  return (
    <section className="card">
      <h2>Manage users</h2>
      <div className="tablewrap">
        <table>
          <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Joined</th><th /></tr></thead>
          <tbody>
            {(data || []).map((u) => (
              <tr key={u.id}>
                <td><strong>{u.name}</strong>{u.id === user.id && <span className="pill blue" style={{ marginLeft: 8 }}>You</span>}</td>
                <td>{u.email}</td>
                <td>
                  <select className="select" value={u.role} aria-label={`Role for ${u.name}`}
                          onChange={(e) => run(() => api.setRole(u.id, e.target.value), `${u.name} is now ${e.target.value === 'admin' ? 'an admin' : 'a user'}.`)}>
                    <option value="user">User</option><option value="admin">Admin</option>
                  </select>
                </td>
                <td className="num">{dateTime(u.created_at)}</td>
                <td style={{ textAlign: 'right' }}>
                  {resetting === u.id ? (
                    <span style={{ display: 'inline-flex', gap: 6 }}>
                      <input className="input" type="text" placeholder="New password" value={pw} onChange={(e) => setPw(e.target.value)} aria-label="New temporary password" />
                      <button className="btn small primary" onClick={() => run(() => api.resetPassword(u.id, pw), `Password reset for ${u.name}. They must change it at next sign-in.`)}>Set</button>
                      <button className="btn small" onClick={() => { setResetting(null); setPw(''); }}>Cancel</button>
                    </span>
                  ) : (
                    <span style={{ display: 'inline-flex', gap: 6 }}>
                      <button className="btn small" onClick={() => setResetting(u.id)}>Reset password</button>
                      <button className="btn small danger" disabled={u.id === user.id} aria-label={`Delete ${u.name}`}
                              onClick={() => window.confirm(`Delete the account for ${u.name}?`) && run(() => api.deleteUser(u.id), `${u.name} was deleted.`)}><Trash2 size={14} aria-hidden="true" /></button>
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="actions"><Msg m={m} /></div>
    </section>
  );
}

export default function Settings() {
  const { user } = useAuth();
  const { data: st } = useStatus();
  return (
    <>
      <div className="pagehead"><div><h1>Settings</h1><p className="sub">Your account{user.role === 'admin' ? ' and user management' : ''}.</p></div></div>
      <div className="stack">
        <Profile />
        <Password />
        {user.role === 'admin' && <Users />}
        <section className="card">
          <h2>System</h2>
          <dl className="kv">
            <dt>Mode</dt><dd>{st?.mode === 'demo' ? 'Demo (simulated lot)' : 'Live camera'}</dd>
            <dt>Camera source</dt><dd>{st?.camera?.source || '–'}</dd>
            <dt>Parking spaces</dt><dd className="num">{st?.summary?.total ?? '–'}</dd>
          </dl>
        </section>
      </div>
    </>
  );
}
