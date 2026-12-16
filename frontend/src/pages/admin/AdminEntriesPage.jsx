import { useSearchParams } from 'react-router-dom';
import PageFrame from '../../components/PageFrame.jsx';
import ConsumptionPage from '../mess/ConsumptionPage.jsx';
import MessReturnPage from '../mess/MessReturnPage.jsx';
import AdjustmentPage from '../stock/AdjustmentPage.jsx';
import WastagePage from '../stock/WastagePage.jsx';
import IssuePage from '../store/IssuePage.jsx';
import ReceiptPage from '../store/ReceiptPage.jsx';

const KINDS = [
  ['receipt', 'Receipt'],
  ['issue', 'Issue'],
  ['return', 'Return'],
  ['consumption', 'Consumption'],
  ['wastage', 'Wastage'],
  ['adjustment', 'Adjustment'],
];

export default function AdminEntriesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const kind = searchParams.get('kind') || 'receipt';

  function renderForm() {
    switch (kind) {
      case 'issue':
        return <IssuePage embedded />;
      case 'return':
        return <MessReturnPage embedded />;
      case 'consumption':
        return <ConsumptionPage embedded />;
      case 'wastage':
        return <WastagePage embedded />;
      case 'adjustment':
        return <AdjustmentPage embedded />;
      default:
        return <ReceiptPage embedded />;
    }
  }

  return (
    <PageFrame title="New stock entry">
      <div className="actions" style={{ marginBottom: '16px' }}>
        {KINDS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={kind === key ? undefined : 'btn-secondary'}
            aria-pressed={kind === key}
            onClick={() => setSearchParams({ kind: key })}
          >
            {label}
          </button>
        ))}
      </div>
      <p className="meta">
        Only the Admin can enter a date older than 3 days (a note is then required).
      </p>
      {renderForm()}
    </PageFrame>
  );
}
