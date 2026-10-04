import { Link } from 'react-router';
import { paths } from '@/routes/paths';

/** On every public page, so a crawler that lands anywhere finds the pages
 * written for search (`useCases.ts`). */
const PRODUCT_LINKS = [
  { label: 'AI resume screening', to: paths.aiResumeScreening },
  { label: 'AI phone screening', to: paths.aiPhoneScreening },
  { label: 'Bulk resume screening', to: paths.bulkResumeScreening },
  { label: 'Guides', to: paths.guides },
];

const LINKS = [
  { label: 'About', to: paths.about },
  { label: 'Privacy', to: paths.privacy },
  { label: 'Terms', to: paths.terms },
  { label: 'Refunds', to: paths.refunds },
  { label: 'Contact', to: paths.contact },
];

export function LandingFooter() {
  return (
    <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line-dark bg-surface-dark px-5 py-6 md:px-8">
      <div className="flex items-center gap-2">
        <div className="flex size-6 items-center justify-center rounded-[5px] bg-primary text-[11px] font-bold text-white">
          H
        </div>
        <span className="text-[13px] font-medium text-ink-muted">HR Mitra</span>
        {/* On every public page, so each one says what the site is about. */}
        <span className="text-[12px] text-ink-muted">· AI resume screening for HR teams</span>
      </div>

      <nav aria-label="Product" className="flex flex-wrap gap-x-6 gap-y-2">
        {PRODUCT_LINKS.map(({ label, to }) => (
          <Link
            key={label}
            to={to}
            className="text-[12px] text-ink-muted transition-colors hover:text-white"
          >
            {label}
          </Link>
        ))}
      </nav>

      <nav aria-label="Policies" className="flex flex-wrap gap-x-6 gap-y-2">
        {LINKS.map(({ label, to }) => (
          /* Colours are a step brighter than the design, which is unreadable
             on this background. */
          <Link
            key={label}
            to={to}
            className="text-[12px] text-ink-muted transition-colors hover:text-white"
          >
            {label}
          </Link>
        ))}
      </nav>

      <p className="text-[12px] text-ink-muted">© 2026 HR Mitra</p>
    </footer>
  );
}
