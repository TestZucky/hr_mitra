import { ArrowRight } from 'lucide-react';
import { useEffect } from 'react';
import { Link } from 'react-router';
import { LandingFooter } from '@/features/marketing/components/LandingFooter';
import { LandingHeader } from '@/features/marketing/components/LandingHeader';
import { paths } from '@/routes/paths';
import { publicPage } from '@/routes/seo';
import { GUIDES, publishedOn } from './guides';

/** Every guide, newest first as they are listed in `guides.ts`. */
export function GuidesIndexPage() {
  useEffect(() => {
    document.title = publicPage(paths.guides)!.title;
    window.scrollTo(0, 0);
  }, []);

  return (
    <div className="flex min-h-dvh flex-col overflow-x-hidden bg-surface text-ink-strong">
      <LandingHeader />
      <main className="flex-1 px-5 pt-10 pb-20 md:px-8 md:pt-16">
        <div className="mx-auto max-w-[760px]">
          <h1 className="text-[32px] leading-[1.15] font-bold tracking-[-1px] text-ink-strong md:text-[42px] md:tracking-[-1.6px]">
            Hiring guides for HR teams
          </h1>
          <p className="mt-4 text-[16px] leading-[1.7] text-ink-muted">
            Practical, step-by-step guides to screening resumes and running phone screens, from the
            team behind HR Mitra.
          </p>
          <ul className="mt-10 space-y-4">
            {GUIDES.map((guide) => (
              <li key={guide.path}>
                <Link
                  to={guide.path}
                  className="group block rounded-2xl border border-line bg-surface p-6 transition-colors hover:border-primary-line"
                >
                  <h2 className="flex items-start justify-between gap-4 text-[19px] leading-[1.35] font-semibold text-ink-strong group-hover:text-primary">
                    {guide.title}
                    <ArrowRight size={18} className="mt-1 shrink-0" aria-hidden />
                  </h2>
                  <p className="mt-2 text-[15px] leading-[1.6] text-ink-muted">
                    {guide.description}
                  </p>
                  <p className="mt-3 text-[13px] text-ink-subtle">
                    {publishedOn(guide.published)} · {guide.minutes} min read
                  </p>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </main>
      <LandingFooter />
    </div>
  );
}
