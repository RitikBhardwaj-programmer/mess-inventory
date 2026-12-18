import { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { useAction } from '../../api/useAction.js';
import { useApiGet } from '../../api/useApiGet.js';
import { useAuth } from '../../auth/AuthContext.jsx';
import { ErrorList, LoadState } from '../../components/Messages.jsx';
import PageFrame from '../../components/PageFrame.jsx';
import { monthStart, today } from '../../lib/dates.js';
import { collectPageErrors } from '../../lib/errors.js';
import { formatQuantity } from '../../lib/quantity.js';
import { saveFile } from '../../lib/saveFile.js';

const REPORT_TYPES = [
  ['issues', 'Issues'],
  ['consumption', 'Consumption'],
  ['issued-vs-consumed', 'Issued vs consumed'],
  ['item-ledger', 'Item ledger'],
  ['losses', 'Losses'],
];

// Each role sees the reports of its own data (the same rows as its History page). The server
// enforces this; the page only hides what would give 403.
const ROLE_REPORTS = {
  ADMIN: { base: '/admin/reports', types: REPORT_TYPES.map(([k]) => k) },
  STORE_MANAGER: { base: '/store/reports', types: ['issues', 'item-ledger', 'losses'] },
  MESS_MANAGER: { base: '/mess/reports', types: REPORT_TYPES.map(([k]) => k) },
};

// The location a manager's ledger and losses always use; null for the Admin, who chooses.
function fixedLocation(user) {
  if (user.role === 'STORE_MANAGER') return 'store';
  if (user.role === 'MESS_MANAGER') return String(user.mess);
  return null;
}

function buildQuery(reportType, values, user) {
  const params = new URLSearchParams();
  const location = fixedLocation(user) ?? values.location;
  if (values.date_from) params.set('date_from', values.date_from);
  if (values.date_to) params.set('date_to', values.date_to);
  if (reportType === 'item-ledger') {
    if (values.item) params.set('item', values.item);
    if (location) params.set('location', location);
  } else if (reportType === 'losses') {
    if (location) params.set('location', location);
    if (values.item) params.set('item', values.item);
    if (values.category) params.set('category', values.category);
  } else {
    // A Mess Manager's reports are always for their own mess; the server adds it.
    if (values.mess && user.role !== 'MESS_MANAGER') params.set('mess', values.mess);
    if (values.item) params.set('item', values.item);
    if (values.category) params.set('category', values.category);
  }
  return params;
}

export default function ReportsPage() {
  const { report: rawType } = useParams();
  const { user, download } = useAuth();
  const { base, types } = ROLE_REPORTS[user.role];
  const reportType = types.includes(rawType) ? rawType : types[0];
  const visibleTypes = REPORT_TYPES.filter(([k]) => types.includes(k));
  const fixed = fixedLocation(user);
  const [searchParams, setSearchParams] = useSearchParams();
  const downloadAction = useAction();

  // A Mess Manager chooses no mess or location, so needs no list of messes.
  const messesState = useApiGet(user.role === 'MESS_MANAGER' ? null : '/api/messes/');
  const itemsState = useApiGet('/api/items/');
  const categoriesState = useApiGet('/api/categories/');

  const applied = {
    date_from: searchParams.get('date_from') || monthStart(),
    date_to: searchParams.get('date_to') || today(),
    mess: searchParams.get('mess') || '',
    location: searchParams.get('location') || '',
    item: searchParams.get('item') || '',
    category: searchParams.get('category') || '',
  };

  const [draft, setDraft] = useState(applied);
  const [prevKey, setPrevKey] = useState(`${reportType}:${searchParams.toString()}`);
  const currentKey = `${reportType}:${searchParams.toString()}`;
  if (currentKey !== prevKey) {
    setPrevKey(currentKey);
    setDraft(applied);
  }

  // The other report types keep the chosen filters. Some call the mess filter "location".
  const switchValues = {
    ...draft,
    mess: draft.mess || (draft.location === 'store' ? '' : draft.location),
    location: draft.location || draft.mess,
  };

  const readyToLoad =
    reportType !== 'item-ledger' || (applied.item !== '' && (fixed || applied.location) !== '');

  const appliedQuery = buildQuery(reportType, applied, user).toString();
  const reportState = useApiGet(readyToLoad ? `/api/reports/${reportType}/?${appliedQuery}` : null);
  const reportData = reportState.data;

  function applyFilters(event) {
    event.preventDefault();
    const next = buildQuery(reportType, draft, user);
    setSearchParams(next);
  }

  async function triggerExport(fmt) {
    const params = buildQuery(reportType, applied, user);
    params.set('export', fmt);
    const url = `/api/reports/${reportType}/?${params.toString()}`;

    await downloadAction.run(async () => {
      const { blob, filename } = await download(url);
      saveFile(blob, filename);
    });
  }

  const messes = messesState.data || [];
  const items = itemsState.data || [];
  const categories = categoriesState.data || [];

  return (
    <PageFrame title={reportData?.title || 'Reports'}>
      <div className="actions" style={{ marginBottom: '16px' }}>
        {visibleTypes.map(([key, label]) => (
          <Link
            key={key}
            to={`${base}/${key}?${buildQuery(key, switchValues, user)}`}
            className={reportType === key ? 'btn' : 'btn btn-secondary'}
            aria-current={reportType === key ? 'page' : undefined}
          >
            {label}
          </Link>
        ))}
      </div>

      <form onSubmit={applyFilters}>
        <div className="filters-bar">
          <label>
            From
            <input
              type="date"
              required
              value={draft.date_from}
              onChange={(e) => setDraft({ ...draft, date_from: e.target.value })}
            />
          </label>
          <label>
            To
            <input
              type="date"
              required
              value={draft.date_to}
              onChange={(e) => setDraft({ ...draft, date_to: e.target.value })}
            />
          </label>

          {fixed !== null && (reportType === 'item-ledger' || reportType === 'losses') ? (
            <p className="meta">
              Location: {user.role === 'STORE_MANAGER' ? 'Store' : 'your mess'}
            </p>
          ) : user.role === 'MESS_MANAGER' ? null : reportType === 'item-ledger' ||
            reportType === 'losses' ? (
            <label>
              Location
              <select
                required={reportType === 'item-ledger'}
                value={draft.location}
                onChange={(e) => setDraft({ ...draft, location: e.target.value })}
              >
                <option value="">
                  {reportType === 'item-ledger' ? 'Choose a location' : 'All locations'}
                </option>
                <option value="store">Store</option>
                {messes.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                    {m.is_active ? '' : ' (inactive)'}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <label>
              Mess
              <select
                value={draft.mess}
                onChange={(e) => setDraft({ ...draft, mess: e.target.value })}
              >
                <option value="">All messes</option>
                {messes.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                    {m.is_active ? '' : ' (inactive)'}
                  </option>
                ))}
              </select>
            </label>
          )}

          <label>
            Item
            <select
              required={reportType === 'item-ledger'}
              value={draft.item}
              onChange={(e) => setDraft({ ...draft, item: e.target.value })}
            >
              <option value="">
                {reportType === 'item-ledger' ? 'Choose an item' : 'All items'}
              </option>
              {items.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.name} ({i.unit_code})
                </option>
              ))}
            </select>
          </label>

          {reportType !== 'item-ledger' && (
            <label>
              Category
              <select
                value={draft.category}
                onChange={(e) => setDraft({ ...draft, category: e.target.value })}
              >
                <option value="">All categories</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
          )}

          <button type="submit">Show report</button>
        </div>
      </form>

      {readyToLoad && reportData && (
        <div className="section-head">
          <div className="meta">
            {reportData.date_from} to {reportData.date_to}
            {reportData.filters.map((f) => ` · ${f.label}: ${f.value}`).join('')}
          </div>
          <div className="actions">
            <button
              type="button"
              className="btn-secondary"
              disabled={downloadAction.busy}
              onClick={() => triggerExport('csv')}
            >
              CSV
            </button>
            <button
              type="button"
              className="btn-secondary"
              disabled={downloadAction.busy}
              onClick={() => triggerExport('xlsx')}
            >
              Excel
            </button>
            <button
              type="button"
              className="btn-secondary"
              disabled={downloadAction.busy}
              onClick={() => triggerExport('pdf')}
            >
              PDF
            </button>
          </div>
        </div>
      )}

      <ErrorList messages={collectPageErrors(downloadAction.errors, downloadAction.fieldErrors)} />

      {!readyToLoad ? (
        <p className="meta">
          {fixed === null
            ? 'Choose an item and location, then click Show report.'
            : 'Choose an item, then click Show report.'}
        </p>
      ) : (
        <LoadState
          loading={reportState.loading && !reportData}
          error={reportState.error}
          onRetry={reportState.reload}
          empty={!reportData}
        >
          {reportData && (
            <>
              {reportData.notes.map((note, idx) => (
                <p key={idx} className="meta">
                  {note}
                </p>
              ))}
              {reportData.sections.map((section, sIdx) => (
                <div key={sIdx}>
                  {section.title && <h2>{section.title}</h2>}
                  {section.rows.length === 0 ? (
                    <p className="meta">No entries for this period.</p>
                  ) : (
                    <div className="table-scroll">
                      <table>
                        <thead>
                          <tr>
                            {section.columns.map((col) => (
                              <th
                                key={col.key}
                                className={col.kind === 'quantity' ? 'num' : undefined}
                              >
                                {col.label}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {section.rows.map((row, rIdx) => (
                            <tr key={rIdx}>
                              {section.columns.map((col) => {
                                const val = row[col.key];
                                const text =
                                  col.kind === 'quantity' ? formatQuantity(val) : (val ?? '');
                                return (
                                  <td
                                    key={col.key}
                                    className={col.kind === 'quantity' ? 'num' : undefined}
                                  >
                                    {text}
                                  </td>
                                );
                              })}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              ))}
            </>
          )}
        </LoadState>
      )}
    </PageFrame>
  );
}
