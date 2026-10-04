import { Check, ChevronDown } from 'lucide-react';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { CtaButton } from './CtaButton';
import { HeroBackdrop } from './HeroBackdrop';

const REASSURANCES = ['Free to use', 'No credit card required', 'Start instantly'];

const CHORES = [
  'Understand the complexity of JD',
  'Go through hundreds of CVs, one by one',
  'Figure out which candidates are a real fit',
  'Pre-screen every candidate before the interview',
];

/*
 * The hero's timeline, in milliseconds. Only the question is on screen at
 * first. Then one chore at a time: it drops in, holds long enough to be read,
 * and the next one arrives as it is struck out. The pitch comes in once the
 * last chore is gone, about 5 s in (2026-10-03: the old 10.5 s, each chore
 * waiting for the last strike, kept visitors waiting for the point).
 * `DROP_MS` and `STRIKE_MS` are the `drop-in` and `strike` keyframe lengths.
 */
const FIRST_CHORE_AT = 400;
const DROP_MS = 550;
const READ_MS = 550;
const STRIKE_MS = 500;
const CHORE_STEP = DROP_MS + READ_MS;
const PITCH_AT = FIRST_CHORE_AT + CHORES.length * CHORE_STEP + STRIKE_MS;
/* The pitch's four parts slide in from the left one after another. */
const PITCH_STEP = 140;

const DROP_IN = 'animate-drop-in motion-reduce:animate-none';
const ENTER_LEFT = 'animate-enter-left motion-reduce:animate-none';

function pitchPart(order: number) {
  return { animationDelay: `${PITCH_AT + order * PITCH_STEP}ms` };
}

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
              'text-[14px] font-semibold tracking-[1.5px] text-primary uppercase md:text-[15px]',
            )}
          >
            What&rsquo;s the job of HR?
          </p>

          <ul className="mt-6 space-y-4">
            {CHORES.map((chore, i) => {
              const arrivesAt = FIRST_CHORE_AT + i * CHORE_STEP;
              return (
                <li
                  key={chore}
                  className={cn(DROP_IN, 'text-balance')}
                  style={{ animationDelay: `${arrivesAt}ms` }}
                >
                  <s
                    className="animate-strike bg-linear-to-r from-ink-subtle to-ink-subtle [box-decoration-break:clone] bg-[length:100%_2px] bg-[position:0_60%] bg-no-repeat text-[26px] leading-[1.2] font-semibold tracking-[-0.6px] text-ink-subtle no-underline motion-reduce:animate-none sm:text-[30px] lg:text-[32px] xl:text-[36px]"
                    style={{ animationDelay: `${arrivesAt + DROP_MS + READ_MS}ms` }}
                  >
                    {chore}
                  </s>
                </li>
              );
            })}
          </ul>
        </div>

        <div className="text-center lg:text-left">
          {/* The heading is the line that says what the product is, in the
              words people search for; search engines weigh the h1 above
              everything else on the page. The big sentence under it is the
              pitch, and reads the same as a paragraph. */}
          <div style={pitchPart(0)} className={ENTER_LEFT}>
            <h1 className="mb-4 text-[14px] font-semibold text-balance text-primary md:text-[15px]">
              AI resume screening and AI phone screening for HR teams
            </h1>
            <p className="text-[34px] leading-[1.08] font-bold tracking-[-1.4px] text-balance text-ink-strong sm:text-[44px] md:text-[50px] md:tracking-[-2.4px]">
              Your HR team has better things to do than{' '}
              <span className="text-primary">read 200 resumes.</span>
            </p>
          </div>

          <p
            style={pitchPart(1)}
            className={cn(
              ENTER_LEFT,
              'mx-auto mt-6 max-w-[52ch] text-[16px] leading-[1.7] text-pretty text-ink-muted lg:mx-0 lg:text-[17px]',
            )}
          >
            HR Mitra reads every resume against your job description, shortlists the best fits with
            the evidence, and runs an AI phone screen with each one.
            <br />
            <span className="font-medium text-ink-strong">
              Let us do the screening. You focus on hiring.
            </span>
          </p>

          <div
            style={pitchPart(2)}
            className={cn(
              ENTER_LEFT,
              'mt-8 flex flex-wrap items-center justify-center gap-3 lg:justify-start',
            )}
          >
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

          <ul
            style={pitchPart(3)}
            className={cn(
              ENTER_LEFT,
              'mt-7 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 lg:justify-start',
            )}
          >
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
