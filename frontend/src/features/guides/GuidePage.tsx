import { ArrowRight } from 'lucide-react';
import { useEffect } from 'react';
import { Link } from 'react-router';
import { CtaButton } from '@/features/marketing/components/CtaButton';
import { LandingFooter } from '@/features/marketing/components/LandingFooter';
import { LandingHeader } from '@/features/marketing/components/LandingHeader';
import { paths } from '@/routes/paths';
import { publicPage } from '@/routes/seo';
import { GUIDES, publishedOn, type Guide } from './guides';

/**
 * The type for long-form reading, set once here so a guide's content is
 * plain headings, paragraphs and lists.
 */
const PROSE = [
  'text-[16px] leading-[1.75] text-ink-body',
  '[&_p]:mt-4 [&_p:first-child]:mt-0',
  '[&_h2]:mt-11 [&_h2]:text-[22px] [&_h2]:leading-[1.3] [&_h2]:font-semibold [&_h2]:tracking-[-0.4px] [&_h2]:text-ink-strong',
  '[&_h3]:mt-7 [&_h3]:text-[17px] [&_h3]:font-semibold [&_h3]:text-ink-strong',
  '[&_ul]:mt-4 [&_ul]:list-disc [&_ul]:space-y-2 [&_ul]:pl-5',
  '[&_ol]:mt-4 [&_ol]:list-decimal [&_ol]:space-y-2 [&_ol]:pl-5',
  '[&_strong]:font-semibold [&_strong]:text-ink',
  '[&_a]:font-medium [&_a]:text-primary [&_a]:underline [&_a]:underline-offset-2 hover:[&_a]:text-primary-hover',
].join(' ');

/** One guide (`guides.ts`), in the front page's header, footer and type. */
export function GuidePage({ guide }: { guide: Guide }) {
  const { path, title, published, minutes, Body } = guide;
  const others = GUIDES.filter((other) => other.path !== path);

  useEffect(() => {
    document.title = publicPage(path)!.title;
    window.scrollTo(0, 0);
  }, [path]);

  return (
    <div className="min-h-dvh overflow-x-hidden bg-surface text-ink-strong">
      <LandingHeader />
      <main className="px-5 pt-10 pb-16 md:px-8 md:pt-16">
        <article className="mx-auto max-w-[720px]">
          <nav aria-label="Breadcrumb" className="text-[13px] text-ink-muted">
            <Link to={paths.landing} className="hover:text-primary">
              HR Mitra
            </Link>
            <span aria-hidden className="mx-2">
              /
            </span>
            <Link to={paths.guides} className="hover:text-primary">
              Guides
            </Link>
          </nav>
          <h1 className="mt-4 text-[32px] leading-[1.15] font-bold tracking-[-1px] text-balance text-ink-strong md:text-[42px] md:tracking-[-1.6px]">
            {title}
          </h1>
          <p className="mt-4 text-[14px] text-ink-muted">
            By the HR Mitra team · {publishedOn(published)} · {minutes} min read
          </p>
          <div className={`mt-9 ${PROSE}`}>
            <Body />
          </div>

          <aside className="mt-14 rounded-2xl border border-primary-line bg-primary-tint p-6 md:p-8">
            <p className="text-[18px] font-semibold text-ink-strong">
              Let AI do the reading and the first call
            </p>
            <p className="mt-2 text-[15px] leading-[1.65] text-ink-body">
              HR Mitra screens every CV against your opening and phone screens the best fits. Free
              to start, no card needed.
            </p>
            <CtaButton className="mt-5" />
          </aside>
        </article>

        <nav aria-label="More guides" className="mx-auto mt-14 max-w-[720px]">
          <p className="text-[13px] font-semibold tracking-[1px] text-ink-muted uppercase">
            More guides
          </p>
          <div className="mt-4 flex flex-col gap-3">
            {others.map((other) => (
              <Link
                key={other.path}
                to={other.path}
                className="flex items-center justify-between gap-3 rounded-2xl border border-line px-5 py-4 text-[15px] font-semibold text-ink-strong transition-colors hover:border-primary-line hover:text-primary"
              >
                {other.title}
                <ArrowRight size={16} className="shrink-0" aria-hidden />
              </Link>
            ))}
          </div>
        </nav>
      </main>
      <LandingFooter />
    </div>
  );
}
