import { useAuth } from '../../auth/AuthContext.jsx';
import PageFrame from '../../components/PageFrame.jsx';

// Placeholder: stage 6 builds pending issues, the daily consumption form and the mess stock.
export default function MessHome() {
  const { user } = useAuth();
  return (
    <PageFrame title="Mess home">
      <p>
        Your mess: <strong>{user.mess_name}</strong>
      </p>
      <p>Pending issues, daily consumption and the stock of your mess will appear here.</p>
    </PageFrame>
  );
}
