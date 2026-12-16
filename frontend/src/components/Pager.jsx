const PAGE_SIZE = 50;

export default function Pager({ page, count, onPage }) {
  const totalPages = Math.max(1, Math.ceil((count || 0) / PAGE_SIZE));
  if (totalPages <= 1) return null;

  return (
    <div className="pager">
      <button
        type="button"
        className="btn-secondary"
        disabled={page <= 1}
        onClick={() => onPage(page - 1)}
      >
        Previous
      </button>
      <span className="meta">
        Page {page} of {totalPages} ({count} total)
      </span>
      <button
        type="button"
        className="btn-secondary"
        disabled={page >= totalPages}
        onClick={() => onPage(page + 1)}
      >
        Next
      </button>
    </div>
  );
}
