import { ApiError } from '../auth/authClient.js';

export const EMPTY_ERRORS = { page: [], fields: {}, rows: {} };

const LOST_UUID_TEXT = 'This ID was already used for another entry.';
const LOST_UUID_HINT = 'Your first save may have worked. Check the history before you save again.';
const MARKED_ROWS_TEXT = 'Check the marked rows below.';

function normalizeMessage(msg) {
  const text = String(msg);
  if (text.includes(LOST_UUID_TEXT)) return LOST_UUID_HINT;
  return text;
}

function fieldLabel(field) {
  const words = field.replaceAll('_', ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function extractFieldMap(obj, targetFields, page) {
  for (const [key, val] of Object.entries(obj)) {
    if (key === 'code') continue;
    if (key === 'detail' || key === 'non_field_errors') {
      const list = Array.isArray(val) ? val : [val];
      list.forEach((m) => page.push(normalizeMessage(m)));
    } else if (Array.isArray(val)) {
      targetFields[key] = val.map(normalizeMessage);
    } else if (val && typeof val === 'object') {
      extractFieldMap(val, targetFields, page);
    } else if (val !== null && val !== undefined) {
      targetFields[key] = [normalizeMessage(val)];
    }
  }
}

export function parseApiError(error) {
  if (!(error instanceof ApiError) || !error.data || typeof error.data !== 'object') {
    return {
      page: ['Something went wrong. Check your connection and try again.'],
      fields: {},
      rows: {},
    };
  }

  const page = [];
  const fields = {};
  const rows = {};

  for (const [key, value] of Object.entries(error.data)) {
    if (key === 'code') continue;
    if (key === 'rows') {
      if (Array.isArray(value)) {
        value.forEach((rowObj, idx) => {
          if (rowObj && typeof rowObj === 'object' && Object.keys(rowObj).length > 0) {
            const rowMap = {};
            const rowPage = [];
            extractFieldMap(rowObj, rowMap, rowPage);
            if (rowPage.length) rowMap._row = rowPage;
            if (Object.keys(rowMap).length) rows[idx] = rowMap;
          }
        });
      } else if (value && typeof value === 'object') {
        for (const [idxKey, rowObj] of Object.entries(value)) {
          const idx = Number(idxKey);
          if (rowObj && typeof rowObj === 'object') {
            const rowMap = {};
            const rowPage = [];
            extractFieldMap(rowObj, rowMap, rowPage);
            if (rowPage.length) rowMap._row = rowPage;
            if (Object.keys(rowMap).length) rows[idx] = rowMap;
          }
        }
      }
      continue;
    }

    if (key === 'replacement' && value && typeof value === 'object' && !Array.isArray(value)) {
      const repFields = {};
      extractFieldMap(value, repFields, page);
      for (const [repKey, repMsgs] of Object.entries(repFields)) {
        fields[`replacement.${repKey}`] = repMsgs;
      }
      continue;
    }

    if (key === 'detail' || key === 'non_field_errors') {
      const list = Array.isArray(value) ? value : [value];
      list.forEach((m) => page.push(normalizeMessage(m)));
    } else if (Array.isArray(value)) {
      fields[key] = value.map(normalizeMessage);
    } else if (value && typeof value === 'object') {
      extractFieldMap(value, fields, page);
    } else if (value !== null && value !== undefined) {
      fields[key] = [normalizeMessage(value)];
    }
  }

  if (page.length === 0 && Object.keys(rows).length > 0) {
    page.push(MARKED_ROWS_TEXT);
  }

  return { page, fields, rows };
}

// True when the server already stored a different entry under this request ID.
export function isUsedRequestId(error) {
  return error instanceof ApiError && String(error.data?.request_id ?? '').includes(LOST_UUID_TEXT);
}

// All messages of a failed request as plain text lines, for a place without form fields.
export function errorMessages(error) {
  if (error instanceof ApiError && error.data && typeof error.data === 'object') {
    const { page, fields } = parseApiError(error);
    const messages = collectPageErrors(page, fields);
    if (messages.length > 0) return messages;
  }
  return [error.message || 'Could not load data.'];
}

function withRows(parsed, rows) {
  const page =
    Object.keys(rows).length > 0 ? parsed.page : parsed.page.filter((m) => m !== MARKED_ROWS_TEXT);
  return { ...parsed, page, rows };
}

export function clearRowErrors(parsed, idx) {
  if (!parsed.rows[idx]) return parsed;
  const rows = { ...parsed.rows };
  delete rows[idx];
  return withRows(parsed, rows);
}

export function removeRowErrors(parsed, idx) {
  const rows = {};
  for (const [key, value] of Object.entries(parsed.rows)) {
    const rowIdx = Number(key);
    if (rowIdx !== idx) rows[rowIdx > idx ? rowIdx - 1 : rowIdx] = value;
  }
  return withRows(parsed, rows);
}

export function fieldErrorsFor(parsedFields, name) {
  return parsedFields?.[name] ?? [];
}

export function collectPageErrors(errors, fieldErrors, shownFields = []) {
  const shown = new Set(shownFields);
  const extra = Object.entries(fieldErrors || {}).flatMap(([field, msgs]) =>
    shown.has(field) ? [] : msgs.map((m) => `${fieldLabel(field)}: ${m}`),
  );
  return [...(errors || []), ...extra];
}
