import { Navigate, useLocation } from 'react-router-dom';
import PageFrame from '../components/PageFrame.jsx';
import { ROLES, useAuth } from './AuthContext.jsx';

const CHANGE_PASSWORD_PATH = '/change-password';

// Guards a route. Anonymous users go to /login, users with a temporary password to
// /change-password, and users with another role to their own home page. This is for
// navigation only: the API enforces the real permissions.
export default function RequireAuth({ role, children }) {
  const { status, user } = useAuth();
  const { pathname } = useLocation();

  if (status === 'loading') {
    return (
      <PageFrame title="Mess Inventory" narrow>
        <p>Loading...</p>
      </PageFrame>
    );
  }
  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: pathname }} />;
  }
  if (user.must_change_password && pathname !== CHANGE_PASSWORD_PATH) {
    return <Navigate to={CHANGE_PASSWORD_PATH} replace />;
  }
  if (role && user.role !== role) {
    return <Navigate to={ROLES[user.role].home} replace />;
  }
  return children;
}
