import { useState } from 'react';
import { EMPTY_ERRORS, parseApiError } from '../lib/errors.js';

// State for one write request: parsed page/field/row errors and a busy flag.
// `run(task)` resolves to true when `task` succeeded.
export function useAction() {
  const [parsed, setParsed] = useState(EMPTY_ERRORS);
  const [busy, setBusy] = useState(false);

  async function run(task) {
    setBusy(true);
    setParsed(EMPTY_ERRORS);
    try {
      await task();
      return true;
    } catch (error) {
      setParsed(parseApiError(error));
      return false;
    } finally {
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
  };
}
