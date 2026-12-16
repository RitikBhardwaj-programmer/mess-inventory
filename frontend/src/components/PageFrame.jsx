import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ROLES, useAuth } from '../auth/AuthContext.jsx';
import { ErrorList } from './Messages.jsx';
import Nav from './Nav.jsx';

function UserBar({ onError }) {
  const { user, logout } = useAuth();
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    onError([]);
    try {
      await logout();
    } catch {
      setBusy(false);
      onError(['You are still logged in. Check your connection and log out again.']);
    }
  }

  return (
    <span className="who">
      <span>
        {user.email} ({ROLES[user.role].label})
      </span>
      {!user.must_change_password && <Link to="/change-password">Change password</Link>}
      <button type="button" onClick={submit} disabled={busy}>
        Log out
      </button>
    </span>
  );
}

// The NIT Srinagar header and footer around one white panel. `narrow` is for small forms.
// A logged-in user sees their name and "Log out" in the top bar.
export default function PageFrame({ title, narrow = false, children }) {
  const { user } = useAuth();
  const [logoutErrors, setLogoutErrors] = useState([]);

  // Each page gets its own browser tab title (WCAG 2.4.2).
  useEffect(() => {
    document.title = `${title} · NIT Srinagar Mess Inventory`;
  }, [title]);

  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header>
        <div className="site-topbar">
          <div className="site-topbar-inner">
            <strong>Mess Inventory</strong>
            {user && <UserBar onError={setLogoutErrors} />}
          </div>
        </div>
        {/* Text only until the college approves a logo. */}
        <div className="site-brand">
          <div className="site-brand-inner">
            <div className="brand-name">
              <span className="brand-full brand-hindi" lang="hi">
                राष्ट्रीय प्रौद्योगिकी संस्थान श्रीनगर
              </span>
              <span className="brand-full brand-english">
                National Institute of Technology Srinagar · Mess Inventory
              </span>
              <span className="brand-short">NIT Srinagar · Mess Inventory</span>
            </div>
          </div>
        </div>
        <Nav />
      </header>
      <main id="main" tabIndex={-1}>
        <ErrorList messages={logoutErrors} />
        <div className={narrow ? 'panel narrow-panel' : 'panel'}>
          <h1>{title}</h1>
          {children}
        </div>
      </main>
      {/* Remove the second line only when the college approves a launch. */}
      <footer className="site-footer">
        <div className="site-footer-inner">
          <div>NIT Srinagar Mess Inventory</div>
          <div>Demo for review, not an official NIT Srinagar service</div>
        </div>
      </footer>
    </>
  );
}
