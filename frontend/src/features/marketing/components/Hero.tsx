import { Check, ChevronDown } from 'lucide-react';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { CtaButton } from './CtaButton';
import { HeroBackdrop } from './HeroBackdrop';

const REASSURANCES = ['Free to use', 'No credit card required', 'Start in minutes'];

const CHORES = [
  'Understand the JD, technically',
  'Read hundreds of CVs, one by one',
  'Understand every candidate',
  'Pre-screen each of them',
];

/*
 * The hero's timeline, in milliseconds. The chores drop in one after another
 * and the pitch arrives beside them. They then hold, long enough to read all
 * four and recognise the week in them, before each is crossed out in turn.
 */
const DROP_START = 150;
const DROP_STEP = 200;
const PITCH_AT = 600;
const STRIKE_START = 3200;
const STRIKE_STEP = 650;

const DROP_IN = 'animate-drop-in motion-reduce:animate-none';

/**
 * The first screen: what an HR team spends its days on, crossed out on the
 * left, and the sentence that replaces it on the right. Below `lg` the pitch
 * stacks under the chores.
 *
 * `-mt-15` and the matching `pt-15` pull the hero up behind the sticky header
 * and push its content back down. The header is transparent until the page
 * moves, so what sits behind it is this section's own backdrop rather than a
 * white bar sitting on top of a tinted one.
 *
 * `100dvh` rather than `vh` so a mobile browser's collapsing address bar
 * cannot push the call to action under the fold.
 */
export function Hero() {
  return (
    <section className="relative isolate -mt-15 flex min-h-dvh items-center overflow-hidden px-5 pt-22 pb-16 md:px-8">
      <HeroBackdrop />

      <div className="mx-auto grid w-full max-w-[1180px] items-center gap-12 lg:grid-cols-[1.05fr_1fr] lg:gap-14">
        <div>
          <p
            className={cn(
              DROP_IN,
              'text-[13px] font-semibold tracking-[1.5px] text-primary uppercase',
            )}
          >
            What&rsquo;s the job of HR?
          </p>

          <ol className="mt-5 space-y-3.5">
            {CHORES.map((chore, i) => {
              const struckAt = { animationDelay: `${STRIKE_START + i * STRIKE_STEP}ms` };
              return (
                <li
                  key={chore}
                  className={DROP_IN}
                  style={{ animationDelay: `${DROP_START + i * DROP_STEP}ms` }}
                >
                  <div
                    className="flex animate-retire items-baseline gap-4 rounded-xl border-2 border-line-strong bg-surface-muted/70 px-5 py-4 motion-reduce:animate-none md:px-5 md:py-4"
                    style={struckAt}
                  >
                    <span className="shrink-0 text-[13px] font-semibold text-ink-subtle tabular-nums">
                      {String(i + 1).padStart(2, '0')}
                    </span>
                    <span className="text-balance">
                      <s
                        className="animate-strike bg-linear-to-r from-ink-strong to-ink-strong [box-decoration-break:clone] bg-[length:100%_4px] bg-[position:0_52%] bg-no-repeat text-[18px] leading-[1.3] font-extrabold tracking-[-0.3px] text-ink-subtle uppercase no-underline motion-reduce:animate-none sm:text-[22px] lg:text-[21px] xl:text-[24px]"
                        style={struckAt}
                      >
                        {chore}
                      </s>
                    </span>
                  </div>
                </li>
              );
            })}
          </ol>
        </div>

        <div
          className={cn(DROP_IN, 'text-center lg:text-left')}
          style={{ animationDelay: `${PITCH_AT}ms` }}
        >
          <h1 className="text-[34px] leading-[1.08] font-bold tracking-[-1.4px] text-balance text-ink-strong sm:text-[44px] md:text-[50px] md:tracking-[-2.4px]">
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
      </div>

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
