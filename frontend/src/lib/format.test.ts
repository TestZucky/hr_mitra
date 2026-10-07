import { describe, expect, it } from 'vitest';
import { formatSalaryRange } from './format';

/**
 * The API sends whole rupees and a period, and this is the one place that
 * turns them into what a job post says: lakhs for a year, rupees for a month
 * (2026-10-05). The cases that matter are a band that is not whole lakhs, a
 * monthly band, and a band an older opening never had.
 */
describe('formatSalaryRange', () => {
  it('reads a yearly band in lakhs, the way a job post writes it', () => {
    expect(formatSalaryRange(1_800_000, 2_400_000, 'YEAR')).toBe('₹18–24 LPA');
  });

  it('keeps a half lakh, because that is a real band', () => {
    expect(formatSalaryRange(1_850_000, 2_475_000, 'YEAR')).toBe('₹18.5–24.75 LPA');
  });

  it("reads a cook's monthly band in rupees, grouped the Indian way", () => {
    expect(formatSalaryRange(25_000, 32_000, 'MONTH')).toBe('₹25,000–32,000 a month');
    expect(formatSalaryRange(150_000, 250_000, 'MONTH')).toBe('₹1,50,000–2,50,000 a month');
    // Lakhs are the rupee's alone.
    expect(formatSalaryRange(8_000, 12_000, 'MONTH', 'AED')).toBe('AED 8,000–12,000 a month');
    expect(formatSalaryRange(100_000, 150_000, 'YEAR', 'USD')).toBe('USD 100,000–150,000 a year');
  });

  it.each([
    ['neither end', null, null, 'YEAR'],
    ['no minimum', null, 2_400_000, 'YEAR'],
    ['no maximum', 1_800_000, null, 'YEAR'],
    ['no period', 1_800_000, 2_400_000, null],
  ] as const)('says nothing rather than guessing when there is %s', (_label, min, max, period) => {
    // An opening older than the columns genuinely has no band. "₹0–24" would
    // be a claim.
    expect(formatSalaryRange(min, max, period)).toBe('-');
  });
});
