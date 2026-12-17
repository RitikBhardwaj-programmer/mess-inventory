import { useRef, useState } from 'react';
import {
  EMPTY_ERRORS,
  clearRowErrors,
  isUsedRequestId,
  parseApiError,
  removeRowErrors,
} from '../lib/errors.js';

// State for one write request: parsed page/field/row errors and a busy flag.
// `run(task)` resolves to true when `task` succeeded, and ignores re-entrant calls while busy.
export function useAction() {
  const [parsed, setParsed] = useState(EMPTY_ERRORS);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const requestIdRef = useRef(null);

  // The same ID is sent again after a lost answer, so a repeated save cannot store twice.
  // It changes after a success, and after the server says that the ID is used (the user is
  // then told to check the history first).
  function requestId() {
    requestIdRef.current ??= crypto.randomUUID();
    return requestIdRef.current;
  }

  async function run(task) {
    if (busyRef.current) return false;
    busyRef.current = true;
    setBusy(true);
    setParsed(EMPTY_ERRORS);
    try {
      await task();
      requestIdRef.current = null;
      return true;
    } catch (error) {
      if (isUsedRequestId(error)) requestIdRef.current = null;
      setParsed(parseApiError(error));
      return false;
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  function clear() {
    setParsed(EMPTY_ERRORS);
  }

  return {
    errors: parsed.page,
    fieldErrors: parsed.fields,
    rowErrors: parsed.rows,
    busy,
    run,
    clear,
    requestId,
    // For errors that the form finds itself, before it sends anything.
    showRowErrors: (rows) => setParsed({ ...EMPTY_ERRORS, rows }),
    // The user changed row `idx`: its errors no longer apply.
    clearRow: (idx) => setParsed((old) => clearRowErrors(old, idx)),
    // The user removed row `idx`: the errors of later rows move up with their rows.
    removeRow: (idx) => setParsed((old) => removeRowErrors(old, idx)),
  };
}
