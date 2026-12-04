import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { Bell, CircleAlert, CircleCheck, Info, TriangleAlert } from 'lucide-react';
import { api, usePoll } from '../api.js';
import { ago } from '../format.js';

const ICONS = { info: Info, success: CircleCheck, warning: TriangleAlert, danger: CircleAlert };

export default function Notifications() {
  const { data, reload } = usePoll(() => api.notifications(20), 5000);
  const [open, setOpen] = useState(false);
  const [seenAtOpen, setSeenAtOpen] = useState(0);
  const box = useRef(null);
  const location = useLocation();
  useEffect(() => setOpen(false), [location.pathname, location.search]);

  useEffect(() => {
    if (!open) return undefined;
    const outside = (e) => box.current && !box.current.contains(e.target) && setOpen(false);
    const esc = (e) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('mousedown', outside);
    document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('mousedown', outside); document.removeEventListener('keydown', esc); };
  }, [open]);

  const toggle = () => {
    const next = !open;
    setOpen(next);
    if (next) {
      setSeenAtOpen(data?.seen_id ?? 0);
      if (data?.unread) setTimeout(() => api.markRead().then(reload).catch(() => {}), 1500);
    }
  };
  const unread = data?.unread ?? 0;

  return (
    <div className="notif" ref={box}>
      <button className="iconbtn" onClick={toggle} aria-label={`Notifications${unread ? `, ${unread} new` : ''}`} aria-expanded={open}>
        <Bell size={19} aria-hidden="true" />
        {unread > 0 && <span className="badge">{unread > 99 ? '99+' : unread}</span>}
      </button>
      {open && (
        <div className="notif-panel" role="dialog" aria-label="Notifications">
          <header>Notifications</header>
          {data?.items?.length ? (
            <ul className="notif-list">
              {data.items.map((n) => {
                const Icon = ICONS[n.level] || Info;
                return (
                  <li key={n.id} className={n.id > seenAtOpen ? 'fresh' : ''}>
                    <span className={`lv ${n.level}`}><Icon size={15} aria-hidden="true" /></span>
                    <span>{n.message}<time>{ago(n.ts)}</time></span>
                  </li>
                );
              })}
            </ul>
          ) : (
            <div className="empty">Nothing yet. Alerts appear here when spaces change.</div>
          )}
        </div>
      )}
    </div>
  );
}
