// The vendor bill or challan of a receipt. The server checks the file's first bytes; this only
// gives a quick message before the upload.

export const BILL_MAX_BYTES = 2 * 1024 * 1024;
export const BILL_ACCEPT = '.pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png';

const ALLOWED = /\.(pdf|jpe?g|png)$/i;

export function checkBillFile(file) {
  if (!ALLOWED.test(file.name)) return 'Choose a PDF, JPG or PNG file.';
  if (file.size === 0) return 'The file is empty.';
  if (file.size > BILL_MAX_BYTES) return 'The file is larger than 2 MB.';
  return '';
}

export function billUrl(movementId) {
  return `/api/stock/movements/${movementId}/bill/`;
}
