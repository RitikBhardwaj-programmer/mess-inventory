import { NavLink } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext.jsx';

export const ROLE_NAV = {
  ADMIN: [
    { to: '/admin', label: 'Dashboard', end: true },
    { to: '/admin/disputes', label: 'Disputes' },
    { to: '/admin/history', label: 'History' },
    { to: '/admin/reports', label: 'Reports' },
    { to: '/admin/items', label: 'Items' },
    { to: '/admin/categories', label: 'Categories' },
    { to: '/admin/units', label: 'Units' },
    { to: '/admin/messes', label: 'Messes' },
    { to: '/admin/vendors', label: 'Vendors' },
    { to: '/admin/users', label: 'Users' },
  ],
  STORE_MANAGER: [
    { to: '/store', label: 'Home', end: true },
    { to: '/store/receipts/new', label: 'Receive' },
    { to: '/store/issues/new', label: 'Issue' },
    { to: '/store/returns', label: 'Returns' },
    { to: '/store/wastage/new', label: 'Wastage' },
    { to: '/store/adjustments/new', label: 'Adjustment' },
    { to: '/store/stock', label: 'Stock' },
    { to: '/store/history', label: 'History' },
    { to: '/store/reports', label: 'Reports' },
    { to: '/store/items', label: 'Items' },
    { to: '/store/units', label: 'Units' },
  ],
  MESS_MANAGER: [
    { to: '/mess', label: 'Home', end: true },
    { to: '/mess/consumption', label: 'Consumption' },
    { to: '/mess/returns/new', label: 'Return' },
    { to: '/mess/wastage/new', label: 'Wastage' },
    { to: '/mess/stock', label: 'Stock' },
    { to: '/mess/history', label: 'History' },
    { to: '/mess/reports', label: 'Reports' },
  ],
};

export default function Nav() {
  const { user } = useAuth();
  if (!user || user.must_change_password) return null;
  const items = ROLE_NAV[user.role] || [];

  return (
    <nav className="site-nav" aria-label="Main navigation">
      <div className="site-nav-inner">
        {items.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) => (isActive ? 'nav-link active' : 'nav-link')}
          >
            {item.label}
          </NavLink>
        ))}
      </div>
    </nav>
  );
}
