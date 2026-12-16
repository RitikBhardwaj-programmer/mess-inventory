// Quantity validation and display using strings only (never JS floats for stock).

const DECIMAL_RE = /^\d+(?:\.\d{1,3})?$/;
const WHOLE_RE = /^\d+$/;

export function checkQuantity(raw, { allowsDecimal = true, allowZero = false } = {}) {
  const text = String(raw ?? '').trim();
  if (!text) return 'Enter a quantity.';
  if (!allowsDecimal && !WHOLE_RE.test(text)) {
    return 'Enter a whole number.';
  }
  if (!DECIMAL_RE.test(text)) {
    return 'Enter a positive number with up to 3 decimal places.';
  }
  const hasNonZero = /[1-9]/.test(text);
  if (!allowZero && !hasNonZero) {
    return 'Enter a number greater than 0.';
  }
  return '';
}

export function formatQuantity(value) {
  if (value === null || value === undefined || value === '') return '';
  const text = String(value).trim();
  if (!text.includes('.')) return text;
  const trimmed = text.replace(/(\.\d*?[1-9])0+$/, '$1').replace(/\.0+$/, '');
  return trimmed === '-0' ? '0' : trimmed;
}
