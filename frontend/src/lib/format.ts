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

/** (18, 24) -> "₹18–24" */
export function formatSalaryRange(min: number, max: number): string {
  return `₹${min}–${max}`;
}
