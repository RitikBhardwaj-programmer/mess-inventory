import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ROLES, useAuth } from '../../auth/AuthContext.jsx';
import { errorMessages } from '../../auth/authClient.js';
import { ErrorList, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';

const FIELDS = [
  ['current', 'Current password', 'current-password'],
  ['next', 'New password', 'new-password'],
  ['repeat', 'Repeat new password', 'new-password'],
];

// Also the page that RequireAuth forces on a user with a temporary password.
export default function ChangePasswordPage() {
  const { user, changePassword } = useAuth();
  const [values, setValues] = useState({ current: '', next: '', repeat: '' });
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const forced = user.must_change_password;

  async function submit(event) {
    event.preventDefault();
    if (values.next !== values.repeat) {
      setErrors(['The two new passwords do not match.']);
      return;
    }
    setBusy(true);
    setErrors([]);
    try {
      await changePassword(values.current, values.next);
      setDone(true);
    } catch (error) {
      setErrors(errorMessages(error));
      setBusy(false);
    }
  }

  const homeLink = <Link to={ROLES[user.role].home}>Go to your home page</Link>;

  if (done) {
    return (
      <PageFrame title="Change password" narrow>
        <Notice>Password changed. Any other device you used is now logged out.</Notice>
        <p>{homeLink}</p>
      </PageFrame>
    );
  }

  return (
    <PageFrame title="Change password" narrow>
      {forced && <p>You have a temporary password. Choose your own password to continue.</p>}
      <form onSubmit={submit}>
        {/* Tells a password manager which account this password belongs to. */}
        <input type="email" autoComplete="username" value={user.email} readOnly hidden />
        {FIELDS.map(([name, label, autoComplete]) => (
          <label key={name}>
            {forced && name === 'current' ? 'Temporary password' : label}{' '}
            <input
              type="password"
              autoComplete={autoComplete}
              required
              value={values[name]}
              onChange={(e) => setValues({ ...values, [name]: e.target.value })}
            />
          </label>
        ))}
        <p className="meta">
          At least 8 characters. Not a common password, not only digits, and not like your email.
        </p>
        <ErrorList messages={errors} />
        <button type="submit" disabled={busy}>
          Change password
        </button>
      </form>
      {!forced && <p>{homeLink}</p>}
    </PageFrame>
  );
}
