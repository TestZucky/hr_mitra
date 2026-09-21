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

/** 847 -> "14m 7s"; null -> "—" */
export function formatDuration(seconds: number | null): string {
  if (seconds === null) return '—';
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
 * `("18.00", "24.00")` -> `"₹18–24"`, and `"—"` when the band is unknown.
 *
 * The API sends `numeric` as a decimal string, so the trailing zeros are
 * dropped for display rather than the number being parsed — a band is written
 * in whole lakhs, and `Number("18.00")` is a round trip through a float for no
 * reason. Either end can be absent: the columns were added to `jobs` after rows
 * already existed, so an older opening genuinely has no answer.
 */
export function formatSalaryRange(min: string | null, max: string | null): string {
  if (min === null || max === null) return '—';
  return `₹${trimDecimals(min)}–${trimDecimals(max)}`;
}

/** `"18.00"` -> `"18"`, `"18.50"` -> `"18.5"`. */
function trimDecimals(amount: string): string {
  return amount.includes('.') ? amount.replace(/\.?0+$/, '') : amount;
}
