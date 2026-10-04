import { Link } from 'react-router';
import { paths } from '@/routes/paths';

const LINKS = [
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

      <nav className="flex gap-6">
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
