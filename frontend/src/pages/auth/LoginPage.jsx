import { useState } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { ROLES, useAuth } from '../../auth/AuthContext.jsx';
import { EMAIL_MAX_LENGTH, errorMessages } from '../../auth/authClient.js';
import { ErrorList } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';

export default function LoginPage() {
  const { status, user, login } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);

  if (status === 'authenticated') {
    // Back to the page that sent the user here; RequireAuth checks role and password again.
    return <Navigate to={location.state?.from ?? ROLES[user.role].home} replace />;
  }

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setErrors([]);
    try {
      await login(email, password);
    } catch (error) {
      setErrors(errorMessages(error));
      setBusy(false);
    }
  }

  return (
    <PageFrame title="Log in" narrow>
      <form onSubmit={submit}>
        <label>
          Email{' '}
          <input
            type="email"
            maxLength={EMAIL_MAX_LENGTH}
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label>
          Password{' '}
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <ErrorList messages={errors} />
        <button type="submit" disabled={busy}>
          Log in
        </button>
      </form>
      <p className="meta">
        The Admin creates the accounts. If you forgot your password, ask the Admin for a new one.
      </p>
    </PageFrame>
  );
}
