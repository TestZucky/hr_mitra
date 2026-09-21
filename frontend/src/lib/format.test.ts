import { describe, expect, it } from 'vitest';
import { formatSalaryRange } from './format';

/**
 * The API sends `numeric` as a decimal string, and this is the one place that
 * turns it into something a person reads. The cases that matter are the ones
 * where a band is not two whole numbers: either end can be absent, and the
 * trailing zeros are noise on a figure written in lakhs.
 */
describe('formatSalaryRange', () => {
  it('reads a whole-lakh band the way a job post writes it', () => {
    expect(formatSalaryRange('18.00', '24.00')).toBe('₹18–24');
  });

  it('keeps a half lakh, because that is a real band', () => {
    expect(formatSalaryRange('18.50', '24.75')).toBe('₹18.5–24.75');
  });

  it.each([
    ['neither end', null, null],
    ['no minimum', null, '24.00'],
    ['no maximum', '18.00', null],
  ])('says nothing rather than guessing when there is %s', (_label, min, max) => {
    // Both columns are nullable: they were added to `jobs` after rows existed,
    // so an older opening genuinely has no band. "₹0–24" would be a claim.
    expect(formatSalaryRange(min, max)).toBe('—');
  });

  it('leaves a figure with no decimal point alone', () => {
    expect(formatSalaryRange('18', '24')).toBe('₹18–24');
  });
});
