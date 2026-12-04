import { Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth.jsx';
import { StatusProvider, useStatus } from './status.jsx';
import TopBar from './components/TopBar.jsx';
import Sidebar from './components/Sidebar.jsx';
import AuthPage from './pages/AuthPage.jsx';
import Dashboard from './pages/Dashboard.jsx';
import LiveParking from './pages/LiveParking.jsx';
import FindParking from './pages/FindParking.jsx';
import History from './pages/History.jsx';
import FeeCalculator from './pages/FeeCalculator.jsx';
import Analytics from './pages/Analytics.jsx';
import ManageParking from './pages/ManageParking.jsx';
import Settings from './pages/Settings.jsx';
import PayParking from './pages/PayParking.jsx';
import Receipt from './pages/Receipt.jsx';
import Payments from './pages/Payments.jsx';
import { Link } from 'react-router-dom';
import { LogIn } from 'lucide-react';
import { Info, ShieldAlert } from 'lucide-react';

function AdminOnly({ children }) {
  const { user } = useAuth();
  if (user.role !== 'admin') {
    return <div className="notice bad"><ShieldAlert size={18} />This page is for administrators only.</div>;
  }
  return children;
}

function Shell() {
  const { user } = useAuth();
  const { data } = useStatus();
  return (
    <div className="app">
      <TopBar />
      <div className="body">
        <Sidebar />
        <main className="main" id="main">
          {user.must_change && (
            <div className="notice"><ShieldAlert size={18} /><span>You are using a temporary password. <Link to="/settings">Change it in Settings</Link>.</span></div>
          )}
          {data?.mode === 'demo' && (
            <div className="notice info"><Info size={18} /><span>Demo mode. The camera image is simulated, but detection, history and fees run on it exactly as they would on a real camera.</span></div>
          )}
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/live" element={<LiveParking />} />
            <Route path="/find" element={<FindParking />} />
            <Route path="/history" element={<History />} />
            <Route path="/fees" element={<FeeCalculator />} />
            <Route path="/analytics" element={<AdminOnly><Analytics /></AdminOnly>} />
            <Route path="/manage" element={<AdminOnly><ManageParking /></AdminOnly>} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/pay" element={<PayParking />} />
            <Route path="/receipt/:no" element={<Receipt />} />
            <Route path="/payments" element={<AdminOnly><Payments /></AdminOnly>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

/** Pages a driver can use without an account: paying the fee and the receipt. */
function PublicShell({ children }) {
  return (
    <div className="app">
      <header className="topbar">
        <Link className="brand" to="/pay"><span className="pmark" aria-hidden="true">P</span>SmartPark</Link>
        <div className="top-right"><Link className="btn small" to="/"><LogIn size={15} aria-hidden="true" />Staff / account login</Link></div>
      </header>
      <main className="main public">{children}</main>
    </div>
  );
}

function Gate() {
  const { user, loading } = useAuth();
  if (loading) return <div className="splash">Loading SmartPark…</div>;
  if (!user) {
    return (
      <Routes>
        <Route path="/pay" element={<PublicShell><PayParking /></PublicShell>} />
        <Route path="/receipt/:no" element={<PublicShell><Receipt /></PublicShell>} />
        <Route path="/register" element={<AuthPage mode="register" />} />
        <Route path="*" element={<AuthPage mode="login" />} />
      </Routes>
    );
  }
  return <StatusProvider><Shell /></StatusProvider>;
}

export default function App() {
  return <AuthProvider><Gate /></AuthProvider>;
}
