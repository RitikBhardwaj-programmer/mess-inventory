// Calendar dates in Asia/Kolkata (India Standard Time, UTC+5:30).

const IST_FORMATTER = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Kolkata',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

export function today(now = new Date()) {
  return IST_FORMATTER.format(now);
}

export function addDays(dateStr, deltaDays) {
  const [year, month, day] = dateStr.split('-').map(Number);
  const utc = Date.UTC(year, month - 1, day + deltaDays);
  const dt = new Date(utc);
  const y = String(dt.getUTCFullYear()).padStart(4, '0');
  const m = String(dt.getUTCMonth() + 1).padStart(2, '0');
  const d = String(dt.getUTCDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function monthStart(now = new Date()) {
  return `${today(now).slice(0, 8)}01`;
}

export function earliestDate(role, now = new Date()) {
  if (role === 'ADMIN') return '';
  return addDays(today(now), -3);
}
