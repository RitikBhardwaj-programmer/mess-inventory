const STATUS_LABELS = {
  PENDING: 'Pending',
  ACCEPTED: 'Accepted',
  DISPUTED: 'Disputed',
  CANCELLED: 'Cancelled',
};

export default function StatusBadge({ status, text }) {
  if (!status && !text) return null;
  const label = text || STATUS_LABELS[status] || status;
  const variant = status ? `badge badge-${status.toLowerCase()}` : 'badge';
  return <span className={variant}>{label}</span>;
}
