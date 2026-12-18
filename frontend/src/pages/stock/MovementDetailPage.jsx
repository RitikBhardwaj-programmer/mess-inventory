import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import CorrectDialog, { canCorrectMovement } from '../../components/CorrectDialog.jsx';
import { ErrorList, FieldError, LoadState, Notice } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import StatusBadge from '../../components/StatusBadge.jsx';
import { BILL_ACCEPT, billUrl, checkBillFile } from '../../lib/bills.js';
import { collectPageErrors } from '../../lib/errors.js';
import { formatQuantity } from '../../lib/quantity.js';
import { saveFile } from '../../lib/saveFile.js';

const BASE_PATH = {
  ADMIN: '/admin/history',
  STORE_MANAGER: '/store/history',
  MESS_MANAGER: '/mess/history',
};

export default function MovementDetailPage() {
  const { id } = useParams();
  const { user, api, download } = useAuth();
  const state = useApiGet(`/api/stock/movements/${id}/`);
  const cancelAction = useAction();
  const billAction = useAction();
  const [billFile, setBillFile] = useState(null);
  const [billError, setBillError] = useState('');

  const [prevId, setPrevId] = useState(id);
  const [correctOpen, setCorrectOpen] = useState(false);
  const [notice, setNotice] = useState('');
  if (id !== prevId) {
    setPrevId(id);
    setCorrectOpen(false);
    setNotice('');
    setBillFile(null);
    setBillError('');
  }

  const movement = state.data;
  const basePath = BASE_PATH[user.role];

  const canCancel =
    movement &&
    movement.status === 'PENDING' &&
    ((movement.type === 'ISSUE' && (user.role === 'STORE_MANAGER' || user.role === 'ADMIN')) ||
      (movement.type === 'RETURN' && (user.role === 'MESS_MANAGER' || user.role === 'ADMIN')));

  async function cancelEntry() {
    setNotice('');
    const kind = movement.type === 'ISSUE' ? 'issues' : 'returns';
    const ok = await cancelAction.run(() =>
      api(`/api/stock/${kind}/${movement.id}/cancel/`, { method: 'POST', body: {} }),
    );
    if (ok) {
      setNotice('Entry cancelled. Full quantity returned.');
      state.reload();
    }
  }

  function chooseBill(event) {
    const file = event.target.files?.[0] || null;
    const message = file ? checkBillFile(file) : '';
    setBillError(message);
    setBillFile(message ? null : file);
  }

  async function attachBill() {
    setNotice('');
    const form = new FormData();
    form.append('file', billFile);
    const ok = await billAction.run(() =>
      api(billUrl(movement.id), { method: 'POST', body: form }),
    );
    if (ok) {
      setBillFile(null);
      setNotice('Bill attached.');
    }
    // Also after an error: a bill attached meanwhile (409) then shows as "Download bill".
    state.reload();
  }

  async function downloadBill() {
    await billAction.run(async () => {
      const { blob, filename } = await download(billUrl(movement.id));
      saveFile(blob, filename);
    });
  }

  const isNotFound = state.error?.status === 404;
  const isReceipt = movement?.type === 'RECEIPT';
  // A correction's new receipt row is not a delivery: its bill stays on the original receipt.
  const canAttachBill =
    isReceipt && movement.takes_bill && !movement.has_bill && user.role === 'STORE_MANAGER';

  return (
    <PageFrame title={`Entry #${id}`}>
      <p>
        <Link to={basePath}>Back to history</Link>
      </p>
      <Notice>{notice}</Notice>
      <ErrorList messages={collectPageErrors(cancelAction.errors, cancelAction.fieldErrors)} />
      <ErrorList messages={collectPageErrors(billAction.errors, billAction.fieldErrors)} />

      <LoadState
        loading={state.loading && !movement}
        error={isNotFound ? new Error('Entry not found.') : state.error}
        onRetry={isNotFound ? null : state.reload}
        empty={!movement}
        emptyText="Entry not found."
      >
        {movement && (
          <>
            <div className="section-head">
              <div>
                <strong>{movement.type}</strong> — {movement.item_name} (
                {formatQuantity(movement.quantity)} {movement.unit_code})
              </div>
              <div className="actions">
                {movement.status && <StatusBadge status={movement.status} />}
                {canCancel && (
                  <button
                    type="button"
                    className="btn-danger"
                    disabled={cancelAction.busy}
                    onClick={cancelEntry}
                  >
                    Cancel {movement.type.toLowerCase()}
                  </button>
                )}
                {canCorrectMovement(user, movement) && (
                  <button type="button" onClick={() => setCorrectOpen(true)}>
                    Correct
                  </button>
                )}
              </div>
            </div>

            <div className="table-scroll">
              <table>
                <tbody>
                  <tr>
                    <th>Date</th>
                    <td>{movement.date}</td>
                  </tr>
                  <tr>
                    <th>Location</th>
                    <td>{movement.mess_name || 'Store'}</td>
                  </tr>
                  {movement.vendor_name && (
                    <tr>
                      <th>Vendor</th>
                      <td>{movement.vendor_name}</td>
                    </tr>
                  )}
                  {movement.invoice_no && (
                    <tr>
                      <th>Invoice #</th>
                      <td>{movement.invoice_no}</td>
                    </tr>
                  )}
                  {isReceipt && (
                    <tr>
                      <th>Bill / challan</th>
                      <td>
                        {movement.has_bill ? (
                          <button
                            type="button"
                            className="btn-secondary"
                            disabled={billAction.busy}
                            onClick={downloadBill}
                          >
                            Download bill
                          </button>
                        ) : canAttachBill ? (
                          <div className="actions">
                            <input
                              type="file"
                              accept={BILL_ACCEPT}
                              aria-label="Bill file"
                              onChange={chooseBill}
                            />
                            <button
                              type="button"
                              disabled={!billFile || billAction.busy}
                              onClick={attachBill}
                            >
                              Attach bill
                            </button>
                            <FieldError messages={billError ? [billError] : []} />
                          </div>
                        ) : movement.takes_bill ? (
                          'None attached'
                        ) : (
                          'Kept on the original receipt (this row comes from a correction)'
                        )}
                      </td>
                    </tr>
                  )}
                  {movement.direction && (
                    <tr>
                      <th>Direction</th>
                      <td>{movement.direction}</td>
                    </tr>
                  )}
                  {movement.reason && (
                    <tr>
                      <th>Reason</th>
                      <td>{movement.reason}</td>
                    </tr>
                  )}
                  {movement.note && (
                    <tr>
                      <th>Note</th>
                      <td>{movement.note}</td>
                    </tr>
                  )}
                  <tr>
                    <th>Recorded by</th>
                    <td>{movement.created_by_name}</td>
                  </tr>
                  <tr>
                    <th>Saved at</th>
                    <td>{new Date(movement.created_at).toLocaleString()}</td>
                  </tr>
                  {movement.reverses && (
                    <tr>
                      <th>Reverses</th>
                      <td>
                        <Link to={`${basePath}/${movement.reverses}`}>#{movement.reverses}</Link>
                      </td>
                    </tr>
                  )}
                  {movement.reversed_by && (
                    <tr>
                      <th>Reversed by</th>
                      <td>
                        <Link to={`${basePath}/${movement.reversed_by}`}>
                          #{movement.reversed_by}
                        </Link>
                      </td>
                    </tr>
                  )}
                  {movement.disputed_issue && (
                    <tr>
                      <th>Disputed issue</th>
                      <td>
                        <Link to={`${basePath}/${movement.disputed_issue}`}>
                          #{movement.disputed_issue}
                        </Link>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {movement.events?.length > 0 && (
              <>
                <h2>Status events</h2>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>When</th>
                        <th>By</th>
                        <th>Change</th>
                        <th>Note</th>
                      </tr>
                    </thead>
                    <tbody>
                      {movement.events.map((ev, i) => (
                        <tr key={i}>
                          <td>{new Date(ev.created_at).toLocaleString()}</td>
                          <td>{ev.actor_name}</td>
                          <td>
                            {ev.from_status ? `${ev.from_status} → ` : ''}
                            {ev.to_status}
                          </td>
                          <td>{ev.note || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}

            <CorrectDialog
              key={movement.id}
              open={correctOpen}
              movement={movement}
              onClose={() => setCorrectOpen(false)}
              onSaved={(savedMovements) => {
                setCorrectOpen(false);
                const replacement = savedMovements[1];
                if (replacement) {
                  const statusMsg =
                    replacement.status === 'ACCEPTED'
                      ? 'Replacement counts at once (Accepted).'
                      : replacement.status === 'PENDING'
                        ? 'Replacement is Pending receiver confirmation.'
                        : 'Replacement saved.';
                  setNotice(`Entry corrected (#${replacement.id}). ${statusMsg}`);
                } else {
                  setNotice('Entry reversed and removed.');
                }
                state.reload();
              }}
            />
          </>
        )}
      </LoadState>
    </PageFrame>
  );
}
