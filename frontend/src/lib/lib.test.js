import { describe, expect, test } from 'vitest';
import { ApiError } from '../auth/authClient.js';
import { addDays, earliestDate, monthStart, today } from './dates.js';
import { collectPageErrors, parseApiError } from './errors.js';
import { checkQuantity, formatQuantity } from './quantity.js';

describe('dates in Asia/Kolkata', () => {
  test('gives the India calendar date at 00:30 IST and 23:30 IST', () => {
    const halfPastMidnightIst = new Date('2026-12-15T19:00:00Z'); // 2026-12-16 00:30 IST
    const halfPastElevenPmIst = new Date('2026-12-16T18:00:00Z'); // 2026-12-16 23:30 IST

    expect(today(halfPastMidnightIst)).toBe('2026-12-16');
    expect(today(halfPastElevenPmIst)).toBe('2026-12-16');
    expect(monthStart(halfPastMidnightIst)).toBe('2026-12-01');
    expect(earliestDate('STORE_MANAGER', halfPastMidnightIst)).toBe('2026-12-13');
    expect(earliestDate('MESS_MANAGER', halfPastElevenPmIst)).toBe('2026-12-13');
    expect(earliestDate('ADMIN', halfPastMidnightIst)).toBe('');
    expect(addDays('2026-03-01', -1)).toBe('2026-02-28');
  });
});

describe('quantity helpers', () => {
  test('validates decimal and whole-number quantities as strings', () => {
    expect(checkQuantity('12.5')).toBe('');
    expect(checkQuantity('0')).toContain('greater than 0');
    expect(checkQuantity('0', { allowZero: true })).toBe('');
    expect(checkQuantity('1.2345')).toContain('3 decimal');
    expect(checkQuantity('1.5', { allowsDecimal: false })).toContain('whole number');
    expect(checkQuantity('5', { allowsDecimal: false })).toBe('');
  });

  test('formats quantities without trailing zeros', () => {
    expect(formatQuantity('12.500')).toBe('12.5');
    expect(formatQuantity('100.000')).toBe('100');
    expect(formatQuantity('0.000')).toBe('0');
    expect(formatQuantity(null)).toBe('');
  });
});

describe('API error parser', () => {
  test('handles detail, field errors, row dicts and row lists', () => {
    const detail = parseApiError(new ApiError(400, { detail: 'Bad request' }));
    expect(detail.page).toEqual(['Bad request']);

    const rowDict = parseApiError(
      new ApiError(400, { rows: { 0: { quantity: ['Only 5 kg in stock.'] } } }),
    );
    expect(rowDict.rows[0].quantity).toEqual(['Only 5 kg in stock.']);
    expect(rowDict.page).toEqual(['Check the marked rows below.']);

    const rowList = parseApiError(new ApiError(400, { rows: [{}, { item: ['Inactive item.'] }] }));
    expect(rowList.rows[0]).toBeUndefined();
    expect(rowList.rows[1].item).toEqual(['Inactive item.']);
  });

  test('turns repeated request_id mismatch into a history check hint', () => {
    const parsed = parseApiError(
      new ApiError(400, { request_id: ['This ID was already used for another entry.'] }),
    );
    expect(parsed.fields.request_id[0]).toContain('Check the history before you save again.');
    expect(collectPageErrors(parsed.page, parsed.fields, [])).toEqual([
      'Request id: Your first save may have worked. Check the history before you save again.',
    ]);
  });
});
