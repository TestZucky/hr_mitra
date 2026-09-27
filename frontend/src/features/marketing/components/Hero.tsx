import { Check, ChevronDown } from 'lucide-react';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { CtaButton } from './CtaButton';
import { DashboardPreview } from './DashboardPreview';
import { HeroBackdrop } from './HeroBackdrop';

const REASSURANCES = ['Free to use', 'No credit card required', 'Start in minutes'];

/**
 * The first screen: the sentence, and the screen it is promising.
 *
 * `-mt-15` and the matching `pt-15` pull the hero up behind the sticky header
 * and push its content back down. The header is transparent until the page
 * moves, so what sits behind it is this section's own backdrop rather than a
 * white bar sitting on top of a tinted one.
 *
 * `100dvh` rather than `vh` so a mobile browser's collapsing address bar
 * cannot push the call to action under the fold. It is a minimum, not a fixed
 * height: below `lg` the product shot stacks under the copy and the hero grows
 * past one screen, which is the only honest thing to do with a 16:10 drawing
 * of a desktop app on a phone.
 */
export function Hero() {
  return (
    <section className="relative isolate -mt-15 flex min-h-dvh items-center overflow-hidden px-5 pt-22 pb-16 md:px-8">
      <HeroBackdrop />

      <div className="mx-auto grid w-full max-w-[1180px] items-center gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.08fr)] lg:gap-14">
        <div className="text-center lg:text-left">
          <h1 className="text-[36px] leading-[1.06] font-bold tracking-[-1.6px] text-balance text-ink-strong sm:text-[44px] md:text-[50px] md:tracking-[-2.4px]">
            Your HR team has better things to do than{' '}
            <span className="text-primary">read 200 resumes.</span>
          </h1>

          <p className="mx-auto mt-6 max-w-[52ch] text-[16px] leading-[1.7] text-pretty text-ink-muted lg:mx-0 lg:text-[17px]">
            HR Mitra reads every CV against what your opening actually asks for, and gives you a
            shortlist with the evidence behind each decision. Then an AI phone screen with every
            candidate who passes.
          </p>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-3 lg:justify-start">
            <CtaButton />
            <a
              href="#how-it-works"
              className={cn(
                buttonStyles({ variant: 'ghost' }),
                'bg-surface/70 px-5 py-3 text-[14px] font-medium text-ink-strong backdrop-blur-sm',
              )}
            >
              See how it works
            </a>
          </div>

          <ul className="mt-7 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 lg:justify-start">
            {REASSURANCES.map((reassurance) => (
              <li
                key={reassurance}
                className="flex items-center gap-[5px] text-[12px] text-ink-subtle"
              >
                <Check size={12} strokeWidth={2.5} className="shrink-0 text-primary" aria-hidden />
                {reassurance}
              </li>
            ))}
          </ul>
        </div>

        {/* Below `lg` this lands under the copy, which is the order the design
            asks for, and, being a grid item rather than a second copy of the
            component, it is rendered once at every width. */}
        <DashboardPreview />
      </div>

      {/* Only pointed at where the hero really is one screen: stacked, the
          bottom of this section is a long way below the first one. */}
      <a
        href="#difference"
        aria-label="See what makes us different"
        className="absolute bottom-7 left-1/2 hidden -translate-x-1/2 text-ink-subtle transition-colors hover:text-primary lg:block"
      >
        <ChevronDown
          size={22}
          strokeWidth={1.75}
          className="animate-cue motion-reduce:animate-none"
        />
      </a>
    </section>
  );
}
