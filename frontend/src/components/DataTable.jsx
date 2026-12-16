import { LoadState } from './Messages.jsx';

export default function DataTable({
  columns,
  rows,
  rowKey = (row, idx) => row.id ?? idx,
  loading = false,
  error = null,
  onRetry,
  emptyText = 'Nothing to show.',
}) {
  return (
    <LoadState
      loading={loading && (!rows || rows.length === 0)}
      error={error}
      onRetry={onRetry}
      empty={!loading && !error && (!rows || rows.length === 0)}
      emptyText={emptyText}
    >
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              {columns.map((col) => (
                <th key={col.key} className={col.align === 'right' ? 'num' : undefined}>
                  {col.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(rows || []).map((row, idx) => (
              <tr key={rowKey(row, idx)}>
                {columns.map((col) => (
                  <td key={col.key} className={col.align === 'right' ? 'num' : undefined}>
                    {col.render ? col.render(row, idx) : row[col.key]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </LoadState>
  );
}
