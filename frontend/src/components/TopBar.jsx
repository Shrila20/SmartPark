import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Search } from 'lucide-react';
import { useAuth } from '../auth.jsx';
import { initials } from '../format.js';
import Notifications from './Notifications.jsx';

export default function TopBar() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [q, setQ] = useState('');
  const submit = (e) => {
    e.preventDefault();
    navigate(q.trim() ? `/history?q=${encodeURIComponent(q.trim())}` : '/history');
  };
  return (
    <header className="topbar">
      <Link to="/" className="brand"><span className="pmark" aria-hidden="true">P</span>SmartPark</Link>
      <form className="search" role="search" onSubmit={submit}>
        <Search size={16} aria-hidden="true" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search parking records, e.g. A3" aria-label="Search parking records" />
      </form>
      <div className="top-right">
        <Notifications />
        <Link to="/settings" className="profile" aria-label="Your profile and settings">
          <span className="avatar" aria-hidden="true">{initials(user.name)}</span>
          <span className="who"><b>{user.name}</b><span>{user.role}</span></span>
        </Link>
      </div>
    </header>
  );
}
