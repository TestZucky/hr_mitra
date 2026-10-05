import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router';
import { GUIDES } from '@/features/guides/guides';
import { paths } from '@/routes/paths';
import { PROFILES } from '@/routes/seo';

interface FooterLink {
  label: string;
  /** A route, or an anchor on the front page. */
  to?: string;
  href?: string;
  /** Another site, opened in a new tab. */
  external?: boolean;
}

/**
 * On every public page, so a crawler that lands anywhere finds every page
 * written for search, and a reader finds the rest without going back to the
 * top. Columns on a wide screen, two to a row on a phone, the brand above.
 */
const COLUMNS: { title: string; links: FooterLink[] }[] = [
  {
    title: 'Product',
    links: [
      { label: 'AI resume screening', to: paths.aiResumeScreening },
      { label: 'AI phone screening', to: paths.aiPhoneScreening },
      { label: 'Bulk resume screening', to: paths.bulkResumeScreening },
      { label: 'For IT hiring', to: paths.itHiring },
      { label: 'For recruitment agencies', to: paths.recruitmentAgencies },
      { label: 'Pricing', href: '/#pricing' },
    ],
  },
  {
    title: 'Guides',
    links: [
      { label: 'All guides', to: paths.guides },
      ...GUIDES.map((guide) => ({ label: guide.title, to: guide.path })),
    ],
  },
  {
    title: 'Company',
    links: [
      { label: 'About', to: paths.about },
      { label: 'Contact', to: paths.contact },
      { label: 'LinkedIn', href: PROFILES.linkedin, external: true },
    ],
  },
  {
    title: 'Legal',
    links: [
      { label: 'Privacy', to: paths.privacy },
      { label: 'Terms', to: paths.terms },
      { label: 'Refunds', to: paths.refunds },
    ],
  },
];

// White at an opacity on the near-black: the palette's greys land too dark
// on it to read comfortably.
const LINK = 'text-[14px] leading-[1.5] text-white/60 transition-colors hover:text-white';

export function LandingFooter() {
  return (
    <footer className="bg-surface-dark px-5 pt-14 pb-8 text-white md:px-8 md:pt-18">
      <div className="mx-auto max-w-[1180px]">
        <div className="grid gap-x-8 gap-y-10 md:grid-cols-[1.4fr_repeat(4,1fr)]">
          <div className="max-w-[320px]">
            <Link to={paths.landing} className="inline-flex items-center gap-2.5">
              <span className="flex size-8 items-center justify-center rounded-[7px] bg-primary text-[15px] font-bold text-white">
                H
              </span>
              <span className="text-[17px] font-semibold">HR Mitra</span>
            </Link>
            <p className="mt-4 text-[14px] leading-[1.65] text-white/60">
              AI resume screening and AI phone screening for HR teams in India. Every CV read, every
              decision yours.
            </p>
            <Link
              to={paths.signup}
              className="mt-5 inline-flex items-center gap-1.5 text-[14px] font-semibold text-primary-soft transition-colors hover:text-white"
            >
              Start free
              <ArrowRight size={15} aria-hidden />
            </Link>
          </div>

          <div className="grid grid-cols-2 gap-x-8 gap-y-10 md:contents">
            {COLUMNS.map((column) => (
              <nav key={column.title} aria-label={column.title}>
                <p className="text-[12px] font-semibold tracking-[1px] text-white/90 uppercase">
                  {column.title}
                </p>
                <ul className="mt-4 space-y-3">
                  {column.links.map((link) => (
                    <li key={link.label}>
                      {link.to ? (
                        <Link to={link.to} className={LINK}>
                          {link.label}
                        </Link>
                      ) : (
                        <a
                          href={link.href}
                          className={LINK}
                          {...(link.external && { target: '_blank', rel: 'noopener' })}
                        >
                          {link.label}
                        </a>
                      )}
                    </li>
                  ))}
                </ul>
              </nav>
            ))}
          </div>
        </div>

        <div className="mt-12 flex flex-col gap-2 border-t border-white/10 pt-6 text-[13px] text-white/50 sm:flex-row sm:items-center sm:justify-between">
          <p>&copy; 2026 HR Mitra</p>
          <p>Built for HR teams in India</p>
        </div>
      </div>
    </footer>
  );
}
