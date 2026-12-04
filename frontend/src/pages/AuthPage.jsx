import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Eye, EyeOff, Navigation, QrCode, Receipt, Video } from 'lucide-react';
import { useAuth } from '../auth.jsx';

export default function AuthPage({ mode }) {
  const { login, register } = useAuth();
  const isRegister = mode === 'register';
  const [form, setForm] = useState({ name: '', email: '', password: '' });
  const [show, setShow] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      if (isRegister) await register(form.name, form.email, form.password);
      else await login(form.email, form.password);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <div className="auth">
      <section className="auth-art" aria-hidden="true">
        <div className="brand"><span className="pmark">P</span>SmartPark</div>
        <div>
          <h2>Find parking in seconds.</h2>
          <ul>
            <li><Video size={18} />Live camera view of every space</li>
            <li><Navigation size={18} />Nearest free space from the entrance</li>
            <li><Receipt size={18} />Automatic parking fee from entry to exit</li>
            <li><QrCode size={18} />Pay by scanning a UPI QR code</li>
          </ul>
        </div>
        <div className="bays-deco">{[1, 0, 1, 1, 0, 1, 0, 0].map((c, i) => <i key={i} className={c ? 'car' : ''} />)}</div>
      </section>
      <main className="auth-form">
        <div className="auth-card">
          <div className="brand"><span className="pmark" aria-hidden="true">P</span>SmartPark</div>
          <h1>{isRegister ? 'Create your account' : 'Welcome to SmartPark'}</h1>
          <p className="sub">Smart Parking Management System</p>
          {error && <div className="notice bad" role="alert">{error}</div>}
          <form onSubmit={submit}>
            {isRegister && (
              <div className="field">
                <label htmlFor="name">Full name</label>
                <input id="name" className="input" value={form.name} onChange={set('name')} autoComplete="name" required minLength={2} maxLength={60} />
              </div>
            )}
            <div className="field">
              <label htmlFor="email">Email address</label>
              <input id="email" className="input" type="email" value={form.email} onChange={set('email')} autoComplete="email" required />
            </div>
            <div className="field">
              <label htmlFor="password">Password</label>
              <div className="pw">
                <input id="password" className="input" type={show ? 'text' : 'password'} value={form.password} onChange={set('password')}
                       autoComplete={isRegister ? 'new-password' : 'current-password'} required minLength={isRegister ? 8 : 1} />
                <button type="button" onClick={() => setShow(!show)} aria-label={show ? 'Hide password' : 'Show password'}>
                  {show ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
              {isRegister && <span className="hint">At least 8 characters, with a letter and a number.</span>}
            </div>
            <button className="btn primary block" disabled={busy}>{busy ? 'Please wait…' : isRegister ? 'Create account' : 'Login'}</button>
          </form>
          {!isRegister && (
            <Link className="btn block paylink" to="/pay"><QrCode size={18} aria-hidden="true" />Pay parking fee (no account needed)</Link>
          )}
          <p className="alt">
            {isRegister ? <>Already have an account? <Link to="/">Login</Link></> : <>New here? <Link to="/register">Register</Link></>}
          </p>
        </div>
      </main>
    </div>
  );
}
