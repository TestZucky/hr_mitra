import { useEffect, type ReactNode } from 'react';
import { useLocation } from 'react-router';
import { LandingFooter } from '@/features/marketing/components/LandingFooter';
import { LandingHeader } from '@/features/marketing/components/LandingHeader';
import { publicPage } from '@/routes/seo';

interface LegalLayoutProps {
  title: string;
  /** One line under the title: what the page is for, or when it last changed. */
  intro: ReactNode;
  children: ReactNode;
}

/**
 * The public pages that are not the landing page, privacy, terms and contact,
 * in the landing page's own header and footer, so leaving the front page does
 * not feel like leaving the site.
 */
export function LegalLayout({ title, intro, children }: LegalLayoutProps) {
  // The same title the build put in this page's HTML (`routes/seo.ts`), so it
  // does not change under a reader arriving from a search result.
  const { pathname } = useLocation();
  const documentTitle = publicPage(pathname)?.title ?? `${title} · HR Mitra`;

  useEffect(() => {
    document.title = documentTitle;
    window.scrollTo(0, 0);
  }, [documentTitle]);

  return (
    <div className="flex min-h-dvh flex-col overflow-x-hidden bg-surface text-ink-strong">
      <LandingHeader />
      <main className="mx-auto w-full max-w-[760px] flex-1 px-5 pt-10 pb-20 md:px-8 md:pt-16">
        <h1 className="text-[32px] leading-[1.15] font-semibold tracking-[-0.8px] text-ink-strong md:text-[40px]">
          {title}
        </h1>
        <p className="mt-3 text-[15px] leading-[1.6] text-ink-muted">{intro}</p>
        <div className="mt-10">{children}</div>
      </main>
      <LandingFooter />
    </div>
  );
}

/** One numbered part of a policy: a heading and its paragraphs or lists. */
export function LegalSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-9 first:mt-0">
      <h2 className="text-[18px] font-semibold tracking-[-0.3px] text-ink-strong">{title}</h2>
      <div className="mt-3 space-y-3 text-[15px] leading-[1.75] text-ink-body [&_li]:mt-1.5 [&_strong]:font-semibold [&_strong]:text-ink [&_ul]:list-disc [&_ul]:pl-5">
        {children}
      </div>
    </section>
  );
}
