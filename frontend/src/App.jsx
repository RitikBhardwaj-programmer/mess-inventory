import { Navigate, Route, Routes } from 'react-router-dom';
import { ROLES, useAuth } from './auth/AuthContext.jsx';
import RequireAuth from './auth/RequireAuth.jsx';
import AdminHome from './pages/admin/AdminHome.jsx';
import CategoriesPage from './pages/admin/CategoriesPage.jsx';
import DisputesPage from './pages/admin/DisputesPage.jsx';
import MessesPage from './pages/admin/MessesPage.jsx';
import UsersPage from './pages/admin/UsersPage.jsx';
import VendorsPage from './pages/admin/VendorsPage.jsx';
import ChangePasswordPage from './pages/auth/ChangePasswordPage.jsx';
import LoginPage from './pages/auth/LoginPage.jsx';
import ItemsPage from './pages/catalog/ItemsPage.jsx';
import UnitsPage from './pages/catalog/UnitsPage.jsx';
import ConsumptionPage from './pages/mess/ConsumptionPage.jsx';
import MessHome from './pages/mess/MessHome.jsx';
import MessReturnPage from './pages/mess/MessReturnPage.jsx';
import ReportsPage from './pages/reports/ReportsPage.jsx';
import AdjustmentPage from './pages/stock/AdjustmentPage.jsx';
import HistoryPage from './pages/stock/HistoryPage.jsx';
import MovementDetailPage from './pages/stock/MovementDetailPage.jsx';
import StockBalancesPage from './pages/stock/StockBalancesPage.jsx';
import WastagePage from './pages/stock/WastagePage.jsx';
import IssuePage from './pages/store/IssuePage.jsx';
import ReceiptPage from './pages/store/ReceiptPage.jsx';
import StoreHome from './pages/store/StoreHome.jsx';
import StoreReturnsPage from './pages/store/StoreReturnsPage.jsx';

// [path, page, the only role that may open it]
const ROLE_PAGES = [
  [ROLES.ADMIN.home, AdminHome, 'ADMIN'],
  ['/admin/disputes', DisputesPage, 'ADMIN'],
  ['/admin/history', HistoryPage, 'ADMIN'],
  ['/admin/history/:id', MovementDetailPage, 'ADMIN'],
  ['/admin/reports/:report', ReportsPage, 'ADMIN'],
  ['/admin/items', ItemsPage, 'ADMIN'],
  ['/admin/categories', CategoriesPage, 'ADMIN'],
  ['/admin/units', UnitsPage, 'ADMIN'],
  ['/admin/messes', MessesPage, 'ADMIN'],
  ['/admin/vendors', VendorsPage, 'ADMIN'],
  ['/admin/users', UsersPage, 'ADMIN'],
  [ROLES.STORE_MANAGER.home, StoreHome, 'STORE_MANAGER'],
  ['/store/receipts/new', ReceiptPage, 'STORE_MANAGER'],
  ['/store/issues/new', IssuePage, 'STORE_MANAGER'],
  ['/store/returns', StoreReturnsPage, 'STORE_MANAGER'],
  ['/store/wastage/new', WastagePage, 'STORE_MANAGER'],
  ['/store/adjustments/new', AdjustmentPage, 'STORE_MANAGER'],
  ['/store/stock', StockBalancesPage, 'STORE_MANAGER'],
  ['/store/history', HistoryPage, 'STORE_MANAGER'],
  ['/store/history/:id', MovementDetailPage, 'STORE_MANAGER'],
  ['/store/items', ItemsPage, 'STORE_MANAGER'],
  ['/store/units', UnitsPage, 'STORE_MANAGER'],
  ['/store/reports/:report', ReportsPage, 'STORE_MANAGER'],
  [ROLES.MESS_MANAGER.home, MessHome, 'MESS_MANAGER'],
  ['/mess/consumption', ConsumptionPage, 'MESS_MANAGER'],
  ['/mess/returns/new', MessReturnPage, 'MESS_MANAGER'],
  ['/mess/wastage/new', WastagePage, 'MESS_MANAGER'],
  ['/mess/stock', StockBalancesPage, 'MESS_MANAGER'],
  ['/mess/history', HistoryPage, 'MESS_MANAGER'],
  ['/mess/history/:id', MovementDetailPage, 'MESS_MANAGER'],
  ['/mess/reports/:report', ReportsPage, 'MESS_MANAGER'],
];

// "/<role>/reports" opens the first report that role sees.
const REPORT_HOMES = [
  ['/admin/reports', '/admin/reports/issues', 'ADMIN'],
  ['/store/reports', '/store/reports/issues', 'STORE_MANAGER'],
  ['/mess/reports', '/mess/reports/issues', 'MESS_MANAGER'],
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
      {REPORT_HOMES.map(([path, target, role]) => (
        <Route
          key={path}
          path={path}
          element={
            <RequireAuth role={role}>
              <Navigate to={target} replace />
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
