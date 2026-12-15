import { Navigate, Route, Routes } from 'react-router-dom';
import { ROLES, useAuth } from './auth/AuthContext.jsx';
import RequireAuth from './auth/RequireAuth.jsx';
import AdminHome from './pages/admin/AdminHome.jsx';
import ChangePasswordPage from './pages/auth/ChangePasswordPage.jsx';
import LoginPage from './pages/auth/LoginPage.jsx';
import MessHome from './pages/mess/MessHome.jsx';
import StoreHome from './pages/store/StoreHome.jsx';

// [path, page, the only role that may open it]
const ROLE_PAGES = [
  [ROLES.ADMIN.home, AdminHome, 'ADMIN'],
  [ROLES.STORE_MANAGER.home, StoreHome, 'STORE_MANAGER'],
  [ROLES.MESS_MANAGER.home, MessHome, 'MESS_MANAGER'],
];

function OwnHome() {
  const { user } = useAuth();
  return <Navigate to={ROLES[user.role].home} replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/change-password"
        element={
          <RequireAuth>
            <ChangePasswordPage />
          </RequireAuth>
        }
      />
      {ROLE_PAGES.map(([path, Page, role]) => (
        <Route
          key={path}
          path={path}
          element={
            <RequireAuth role={role}>
              <Page />
            </RequireAuth>
          }
        />
      ))}
      {/* "/" and unknown addresses */}
      <Route
        path="*"
        element={
          <RequireAuth>
            <OwnHome />
          </RequireAuth>
        }
      />
    </Routes>
  );
}
