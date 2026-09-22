import { Check, ChevronDown, Sparkles } from 'lucide-react';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { CtaButton } from './CtaButton';
import { HeroBackdrop } from './HeroBackdrop';

const REASSURANCES = ['Free to use', 'No credit card required', 'Start in minutes'];

/**
 * The first screen, and nothing but the first screen: one sentence, big enough
 * that there is no question what this is for.
 *
 * `100dvh` minus the header's own `h-15` means the hero ends exactly where the
 * viewport does — `dvh` rather than `vh` so a mobile browser's collapsing
 * address bar cannot push the call to action under the fold.
 */
export function Hero() {
  return (
    <section className="relative isolate flex min-h-[calc(100dvh-3.75rem)] flex-col items-center justify-center overflow-hidden px-5 py-20 text-center md:px-8">
      <HeroBackdrop />

      <span className="mb-7 inline-flex items-center gap-2 rounded-full border border-primary-line bg-surface/75 py-1.5 pr-4 pl-3 text-[12px] font-medium text-primary shadow-[0_6px_18px_-12px_rgba(10,10,8,0.5)] backdrop-blur-sm">
        <Sparkles size={13} strokeWidth={2} aria-hidden />
        AI pre-screening for HR teams
      </span>

      {/* One sentence per line, which is what the break is for — left to
          balance itself the second sentence splits after "meeting" and the
          promise lands on a line of its own. Below `sm` there is no room for
          either sentence in one line and both simply wrap. */}
      <h1 className="max-w-[22ch] text-[40px] leading-[1.03] font-bold tracking-[-2px] text-ink-strong sm:text-[52px] md:text-[64px] md:tracking-[-3.2px] lg:text-[72px]">
        Stop reading resumes.
        <br />
        <span className="text-primary">Start meeting candidates.</span>
      </h1>

      <p className="mt-7 max-w-[24ch] text-[19px] leading-[1.35] font-medium text-balance text-ink-body md:text-[23px]">
        Your HR team has better things to do than read 200 resumes.
      </p>

      <p className="mt-5 max-w-[58ch] text-[15px] leading-[1.7] text-pretty text-ink-muted md:text-[16px]">
        HR Mitra talks to candidates, asks the right screening questions, and gives you a shortlist
        of people worth interviewing.
      </p>

      <div className="mt-9 flex flex-wrap items-center justify-center gap-3">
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

      <ul className="mt-7 flex flex-wrap items-center justify-center gap-x-5 gap-y-2">
        {REASSURANCES.map((reassurance) => (
          <li key={reassurance} className="flex items-center gap-[5px] text-[12px] text-ink-subtle">
            <Check size={12} strokeWidth={2.5} className="shrink-0 text-primary" aria-hidden />
            {reassurance}
          </li>
        ))}
      </ul>

      {/* The only thing below the fold is the rest of the page, so the hero
          says so. Absolute, so the block above stays optically centred. */}
      <a
        href="#demo"
        aria-label="See the product"
        className="absolute bottom-7 hidden text-ink-subtle transition-colors hover:text-primary md:block"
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
