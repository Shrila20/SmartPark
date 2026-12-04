import { NavLink } from 'react-router-dom';
import { Calculator, ChartColumn, History, IndianRupee, LayoutDashboard, LogOut, Navigation, QrCode, Settings, SquareParking, Video } from 'lucide-react';
import { useAuth } from '../auth.jsx';
import { useStatus } from '../status.jsx';

const ITEMS = [
  ['/', 'Dashboard', LayoutDashboard],
  ['/live', 'Live Parking', Video],
  ['/find', 'Find Parking', Navigation],
  ['/history', 'Parking History', History],
  ['/fees', 'Fee Calculator', Calculator],
  ['/pay', 'Pay Parking Fee', QrCode],
  ['/payments', 'Payments', IndianRupee, true],
  ['/analytics', 'Analytics', ChartColumn, true],
  ['/manage', 'Manage Parking', SquareParking, true],
  ['/settings', 'Settings', Settings],
];

export default function Sidebar() {
  const { user, logout } = useAuth();
  const { data } = useStatus();
  return (
    <aside className="sidebar">
      <nav aria-label="Main" style={{ display: 'contents' }}>
        {ITEMS.filter(([, , , adminOnly]) => !adminOnly || user.role === 'admin').map(([to, label, Icon]) => (
          <NavLink key={to} to={to} end={to === '/'}><Icon size={19} aria-hidden="true" />{label}</NavLink>
        ))}
      </nav>
      <span className="grow" />
      <button onClick={logout}><LogOut size={19} aria-hidden="true" />Logout</button>
      <div className="foot">{data?.mode === 'demo' ? 'Demo mode: simulated lot' : data?.camera?.source || ''}</div>
    </aside>
  );
}
