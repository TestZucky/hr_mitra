import { Check, ChevronDown } from 'lucide-react';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { CtaButton } from './CtaButton';
import { HeroBackdrop } from './HeroBackdrop';

const REASSURANCES = ['Free to use', 'No credit card required', 'Start in minutes'];

const CHORES = [
  'Understand the job requirement, technically',
  'Read hundreds of CVs, one by one',
  'Understand every candidate',
  'Pre-screen each of them',
];

/*
 * The hero's timeline, in milliseconds. The chores drop in one after another,
 * then are crossed out one after another, and only then does the answer
 * arrive, with everything under it following straight after.
 */
const DROP_START = 200;
const DROP_STEP = 250;
const STRIKE_START = DROP_START + CHORES.length * DROP_STEP + 450;
const STRIKE_STEP = 380;
const ANSWER_AT = STRIKE_START + CHORES.length * STRIKE_STEP + 250;
const REST_AT = ANSWER_AT + 300;

const DROP_IN = 'animate-drop-in motion-reduce:animate-none';

/**
 * The first screen: what an HR team spends its days on, crossed out, and the
 * sentence that replaces it.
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

      <div className="mx-auto w-full max-w-[860px] text-center">
        <p
          className={cn(
            DROP_IN,
            'text-[13px] font-semibold tracking-[1.5px] text-primary uppercase',
          )}
        >
          What&rsquo;s the job of HR?
        </p>

        <ul className="mt-5 space-y-2 md:space-y-2.5">
          {CHORES.map((chore, i) => (
            <li
              key={chore}
              className={cn(
                DROP_IN,
                'text-[21px] leading-[1.3] font-semibold tracking-[-0.4px] text-balance sm:text-[26px] md:text-[30px]',
              )}
              style={{ animationDelay: `${DROP_START + i * DROP_STEP}ms` }}
            >
              <s
                className="animate-strike bg-linear-to-r from-ink-subtle to-ink-subtle [box-decoration-break:clone] bg-[length:100%_3px] bg-[position:0_58%] bg-no-repeat text-ink-subtle no-underline motion-reduce:animate-none"
                style={{ animationDelay: `${STRIKE_START + i * STRIKE_STEP}ms` }}
              >
                {chore}
              </s>
            </li>
          ))}
        </ul>

        <h1
          className={cn(
            DROP_IN,
            'mt-10 text-[34px] leading-[1.08] font-bold tracking-[-1.4px] text-balance text-ink-strong sm:text-[44px] md:text-[54px] md:tracking-[-2.4px]',
          )}
          style={{ animationDelay: `${ANSWER_AT}ms` }}
        >
          Your HR team has better things to do than{' '}
          <span className="text-primary">read 200 resumes.</span>
        </h1>

        <div className={DROP_IN} style={{ animationDelay: `${REST_AT}ms` }}>
          <p className="mx-auto mt-6 max-w-[56ch] text-[16px] leading-[1.7] text-pretty text-ink-muted lg:text-[17px]">
            HR Mitra reads every CV against what your opening actually asks for, and gives you a
            shortlist with the evidence behind each decision. Then an AI phone screen with every
            candidate who passes.
          </p>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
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
