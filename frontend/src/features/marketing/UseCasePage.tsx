import { ArrowRight } from 'lucide-react';
import { useEffect } from 'react';
import { Link } from 'react-router';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import { publicPage } from '@/routes/seo';
import { CtaButton } from './components/CtaButton';
import { Faq } from './components/Faq';
import { FinalCta } from './components/FinalCta';
import { LandingFooter } from './components/LandingFooter';
import { LandingHeader } from './components/LandingHeader';
import { Reveal } from './components/Reveal';
import { ScreenFigure } from './components/ScreenFigure';
import { YouTubeVideo } from './components/YouTubeVideo';
import { SectionHeading } from './components/SectionHeading';
import { USE_CASES, type UseCase } from './useCases';
import { isPublished } from './videos';

/**
 * One of the use-case pages (`useCases.ts`), in the front page's header,
 * footer and type: what it is, how it works in four steps, what it does for
 * the HR, its own FAQ, and links to the others. The links matter for
 * search as much as for the reader: a page nothing links to is a page a
 * crawler rarely finds.
 */
export function UseCasePage({ useCase }: { useCase: UseCase }) {
  const { path, topic, heading, lead, screen, video, steps, benefits, faqs } = useCase;
  const others = USE_CASES.filter((other) => other.path !== path);

  useEffect(() => {
    document.title = publicPage(path)!.title;
    window.scrollTo(0, 0);
  }, [path]);

  return (
    <div className="min-h-dvh overflow-x-hidden bg-surface text-ink-strong">
      <LandingHeader />
      <main>
        <section className="border-b border-line-soft bg-surface-muted px-5 pt-12 pb-16 md:px-8 md:pt-20 md:pb-22">
          <div className="mx-auto max-w-[820px] text-center">
            <p className="text-[14px] font-semibold tracking-[1.5px] text-primary uppercase">
              {topic}
            </p>
            <h1 className="mt-4 text-[34px] leading-[1.1] font-bold tracking-[-1.4px] text-balance text-ink-strong md:text-[48px] md:tracking-[-2.2px]">
              {heading}
            </h1>
            <p className="mx-auto mt-6 max-w-[60ch] text-[16px] leading-[1.7] text-pretty text-ink-muted md:text-[17px]">
              {lead}
            </p>
            <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
              <CtaButton />
              <a
                href="/#pricing"
                className={cn(
                  buttonStyles({ variant: 'ghost' }),
                  'px-5 py-3 text-[14px] font-medium text-ink-strong',
                )}
              >
                See pricing
              </a>
            </div>
          </div>
        </section>

        <section className="px-5 pt-12 md:px-8 md:pt-16">
          <div className="mx-auto max-w-[900px]">
            <ScreenFigure screen={screen} />
            {video && isPublished(video) && <YouTubeVideo video={video} className="mt-10" />}
          </div>
        </section>

        <section className="px-5 py-14 md:px-8 md:py-22">
          <div className="mx-auto max-w-[1100px]">
            <Reveal>
              <SectionHeading title={`How ${topic} works`} center className="mb-10 md:mb-12" />
            </Reveal>
            <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {steps.map((step, index) => (
                <li key={step.title}>
                  <Reveal delay={index * 80} className="h-full">
                    <div className="h-full rounded-2xl border border-line bg-surface p-6 shadow-[0_1px_12px_rgba(0,0,0,0.04)]">
                      <span className="flex size-8 items-center justify-center rounded-full bg-primary-tint text-[14px] font-bold text-primary">
                        {index + 1}
                      </span>
                      <h3 className="mt-4 text-[17px] font-semibold text-ink-strong">
                        {step.title}
                      </h3>
                      <p className="mt-2 text-[15px] leading-[1.65] text-ink-muted">{step.body}</p>
                    </div>
                  </Reveal>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="border-y border-line-soft bg-surface-muted px-5 py-14 md:px-8 md:py-22">
          <div className="mx-auto max-w-[900px]">
            <Reveal>
              <SectionHeading title="What it does for you" center className="mb-10 md:mb-12" />
            </Reveal>
            <div className="grid gap-4 md:grid-cols-2">
              {benefits.map((benefit, index) => (
                <Reveal key={benefit.title} delay={(index % 2) * 80} className="h-full">
                  <div className="h-full rounded-2xl border border-line bg-surface p-6">
                    <h3 className="text-[17px] font-semibold text-ink-strong">{benefit.title}</h3>
                    <p className="mt-2 text-[15px] leading-[1.65] text-ink-muted">{benefit.body}</p>
                  </div>
                </Reveal>
              ))}
            </div>
          </div>
        </section>

        <Faq items={faqs} title={`Questions about ${topic}`} />

        <nav
          aria-label="More from HR Mitra"
          className="border-t border-line-soft px-5 py-12 md:px-8"
        >
          <div className="mx-auto grid max-w-[900px] gap-3 sm:grid-cols-2 md:grid-cols-3">
            {others.map((other) => (
              <Link
                key={other.path}
                to={other.path}
                className="group flex flex-1 items-center justify-between gap-3 rounded-2xl border border-line px-5 py-4 text-[15px] font-semibold text-ink-strong transition-colors hover:border-primary-line hover:text-primary"
              >
                {capitalise(other.topic)}
                <ArrowRight size={16} className="shrink-0" aria-hidden />
              </Link>
            ))}
            <Link
              to={paths.landing}
              className="group flex flex-1 items-center justify-between gap-3 rounded-2xl border border-line px-5 py-4 text-[15px] font-semibold text-ink-strong transition-colors hover:border-primary-line hover:text-primary"
            >
              All of HR Mitra
              <ArrowRight size={16} className="shrink-0" aria-hidden />
            </Link>
          </div>
        </nav>

        <FinalCta />
      </main>
      <LandingFooter />
    </div>
  );
}

function capitalise(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}
