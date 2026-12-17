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

const REPORT_TYPES = [
  ['issues', 'Issues'],
  ['consumption', 'Consumption'],
  ['issued-vs-consumed', 'Issued vs consumed'],
  ['item-ledger', 'Item ledger'],
  ['losses', 'Losses'],
];

function buildQuery(reportType, values) {
  const params = new URLSearchParams();
  if (values.date_from) params.set('date_from', values.date_from);
  if (values.date_to) params.set('date_to', values.date_to);
  if (reportType === 'item-ledger') {
    if (values.item) params.set('item', values.item);
    if (values.location) params.set('location', values.location);
  } else if (reportType === 'losses') {
    if (values.location) params.set('location', values.location);
    if (values.item) params.set('item', values.item);
    if (values.category) params.set('category', values.category);
  } else {
    if (values.mess) params.set('mess', values.mess);
    if (values.item) params.set('item', values.item);
    if (values.category) params.set('category', values.category);
  }
  return params;
}

export default function ReportsPage() {
  const { report: rawType } = useParams();
  const reportType = REPORT_TYPES.some(([k]) => k === rawType) ? rawType : 'issues';
  const [searchParams, setSearchParams] = useSearchParams();
  const { download } = useAuth();
  const downloadAction = useAction();

  const messesState = useApiGet('/api/messes/');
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
    reportType !== 'item-ledger' || (applied.item !== '' && applied.location !== '');

  const appliedQuery = buildQuery(reportType, applied).toString();
  const reportState = useApiGet(readyToLoad ? `/api/reports/${reportType}/?${appliedQuery}` : null);
  const reportData = reportState.data;

  function applyFilters(event) {
    event.preventDefault();
    const next = buildQuery(reportType, draft);
    setSearchParams(next);
  }

  async function triggerExport(fmt) {
    const params = buildQuery(reportType, applied);
    params.set('export', fmt);
    const url = `/api/reports/${reportType}/?${params.toString()}`;

    await downloadAction.run(async () => {
      const { blob, filename } = await download(url);
      const objectUrl = URL.createObjectURL(blob);
      try {
        const anchor = document.createElement('a');
        anchor.href = objectUrl;
        anchor.download = filename;
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
      } finally {
        URL.revokeObjectURL(objectUrl);
      }
    });
  }

  const messes = messesState.data || [];
  const items = itemsState.data || [];
  const categories = categoriesState.data || [];

  return (
    <PageFrame title={reportData?.title || 'Reports'}>
      <div className="actions" style={{ marginBottom: '16px' }}>
        {REPORT_TYPES.map(([key, label]) => (
          <Link
            key={key}
            to={`/admin/reports/${key}?${buildQuery(key, switchValues)}`}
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

          {reportType === 'item-ledger' || reportType === 'losses' ? (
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
        <p className="meta">Choose an item and location, then click Show report.</p>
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
