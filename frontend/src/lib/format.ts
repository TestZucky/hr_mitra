import type { SalaryPeriod } from '@/types';

const LOCALE = 'en-IN';

/** "Priya Nair" -> "PN" */
export function getInitials(name: string): string {
  return name
    .split(' ')
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase();
}

/** 847 -> "14m 7s"; null -> "-" */
export function formatDuration(seconds: number | null): string {
  if (seconds === null) return '-';
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

/** "2026-09-15T10:00:00" -> "15 Sept 2026" */
export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(LOCALE, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

/** "2026-09-15T10:00:00" -> "15 Sept 2026, 10:00 am" */
export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString(LOCALE, { dateStyle: 'medium', timeStyle: 'short' });
}

/**
 * An opening's pay band the way its job post writes it: `"₹18–24 LPA"` for a
 * year, `"₹25,000–32,000 a month"` for a month (2026-10-05), and `"-"` when
 * the band is unknown. Lakhs are the rupee's alone (2026-10-07): a band in any
 * other currency is its code and whole amounts, `"AED 8,000–12,000 a month"`,
 * `"USD 100,000–120,000 a year"`.
 *
 * The API sends whole units, the period and the currency. A year in rupees is
 * shown in lakhs, to at most two places (`1850000` is 18.5), and a month in
 * rupees grouped the Indian way. Any of the three can be absent: an opening
 * older than the columns genuinely has no answer.
 */
export function formatSalaryRange(
  min: number | null,
  max: number | null,
  period: SalaryPeriod | null,
  currency = 'INR',
): string {
  if (min === null || max === null || period === null) return '-';
  if (currency !== 'INR') {
    const whole = (value: number) => value.toLocaleString('en-US');
    return `${currency} ${whole(min)}–${whole(max)} ${period === 'MONTH' ? 'a month' : 'a year'}`;
  }
  if (period === 'MONTH') return `₹${amount(min)}–${amount(max)} a month`;
  return `₹${amount(min / LAKH)}–${amount(max / LAKH)} LPA`;
}

const LAKH = 100_000;

/** `25000` -> `"25,000"`, `18.5` -> `"18.5"`. */
function amount(value: number): string {
  return value.toLocaleString(LOCALE, { maximumFractionDigits: 2 });
}
