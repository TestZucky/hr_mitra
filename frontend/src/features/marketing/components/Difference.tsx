import { ArrowRight, CircleCheck } from 'lucide-react';
import { cn } from '@/lib/cn';
import { useScrollProgress } from '@/lib/useScrollProgress';
import { CV_PRICE_RUPEES, FREE_PLAN } from '@/features/plan/payAsYouScan';
import { funnel, totalMinutes } from '../timeModel';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';

/**
 * The difference as numbers a reader takes in at a glance: one wide tile for
 * the time (the claim that matters), small tiles for the rest, and a strip for
 * the four steps. Every number comes from the time model (`timeModel.ts`) or
 * the price list (`payAsYouScan.ts`), never typed in here.
 *
 * One column on a phone, two from `sm`, three from `lg`; the strip runs down
 * the tile on a phone, two by two from `sm`, and across it from `lg`.
 *
 * On this near-black the greys from the product palette land around 3.7:1, so
 * every piece of text here is white at an opacity instead.
 */
const RESUMES = 100;

function formatDuration(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${rest} min`;
  return rest === 0 ? `${hours}h` : `${hours}h ${rest}m`;
}

const TILE = 'h-full rounded-2xl border border-line-dark bg-white/[0.035] p-6 md:p-7';
const EYEBROW = 'text-[10.5px] font-bold tracking-[1.2px] text-white/55 uppercase';
const BIG = 'text-[44px] leading-none font-bold tracking-[-1.6px] tabular-nums md:text-[52px]';
const CAPTION = 'mt-2.5 text-[14px] leading-[1.55] text-white/70';

const STEPS = [
  { name: 'Upload', detail: 'about 5 minutes' },
  { name: 'Screened', detail: 'every CV, against the opening' },
  { name: 'Phone screened', detail: 'the top fits, by our AI' },
  { name: 'Ranked', detail: 'ready for you to meet' },
];

export function Difference({ roomForVideo = false }: { roomForVideo?: boolean }) {
  const stages = funnel(RESUMES);
  const manual = formatDuration(totalMinutes(stages, 'manual'));
  const mitra = formatDuration(totalMinutes(stages, 'mitra'));

  return (
    <section
      id="difference"
      className={cn(
        'scroll-mt-15 overflow-hidden bg-surface-dark px-5 pb-16 md:px-8 md:pb-24',
        // The video above overlaps this section's top by half its height.
        roomForVideo ? 'pt-[calc(var(--video-half)+4rem)]' : 'pt-16 md:pt-24',
      )}
    >
      <div className="mx-auto max-w-[1040px]">
        <Reveal>
          <SectionHeading
            title={<span className="text-white">What makes our resume screening different?</span>}
            lead="The numbers for one role and a hundred CVs. No story needed."
            center
            className="mb-12 md:mb-14 [&>p]:max-w-[640px] [&>p]:text-white/70"
          />
        </Reveal>

        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 md:gap-4 lg:grid-cols-3">
          <Reveal className="sm:col-span-2">
            <div className={`${TILE} flex flex-col justify-center`}>
              <div className={EYEBROW}>Screening {RESUMES} CVs</div>
              <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2">
                <span className="text-[26px] leading-none font-semibold tracking-[-0.8px] text-white/45 tabular-nums line-through decoration-reject-line decoration-[3px] md:text-[36px]">
                  {manual}
                </span>
                <ArrowRight
                  size={26}
                  strokeWidth={2.2}
                  className="hidden shrink-0 text-primary-soft sm:block"
                  aria-hidden
                />
                <span className="text-[52px] leading-none font-bold tracking-[-2px] text-primary-soft tabular-nums md:text-[68px]">
                  {mitra}
                </span>
              </div>
              <p className={CAPTION}>
                Of your own time, from a full stack to your best fits, phone screens already done.
              </p>
            </div>
          </Reveal>

          <Reveal delay={80}>
            <div className="h-full rounded-2xl border border-primary/60 bg-primary/[0.12] p-6 shadow-[0_0_40px_-12px_rgba(26,107,74,0.9)] md:p-7">
              <div className={`${BIG} text-primary-soft`}>2</div>
              <p className="mt-2.5 text-[15px] leading-[1.5] font-semibold text-white">
                best fits, already phone screened
              </p>
              <p className="mt-1 text-[13.5px] text-white/60">ranked, scored, ready to meet</p>
            </div>
          </Reveal>

          <Reveal delay={120}>
            <div className={TILE}>
              <div className={`${BIG} text-white`}>
                {RESUMES}
                <span className="text-[22px] font-medium tracking-[-0.4px] text-white/50">
                  {' '}
                  of {RESUMES}
                </span>
              </div>
              <p className={CAPTION}>CVs actually read, not skimmed</p>
            </div>
          </Reveal>

          <Reveal delay={160}>
            <div className={TILE}>
              <div className={`${BIG} text-white`}>0</div>
              <p className={CAPTION}>CVs left unread at the bottom of the pile</p>
            </div>
          </Reveal>

          <Reveal delay={200}>
            <div className={TILE}>
              <div className={`${BIG} text-white`}>
                &#8377;{CV_PRICE_RUPEES}
                <span className="text-[22px] font-medium tracking-[-0.4px] text-white/50">
                  {' '}
                  a CV
                </span>
              </div>
              <p className={CAPTION}>
                Pay only for what you screen. Start free with {FREE_PLAN.cvs} CVs.
              </p>
            </div>
          </Reveal>

          <Reveal delay={240} className="sm:col-span-2 lg:col-span-3">
            <StepsProgress />
          </Reveal>
        </div>
      </div>
    </section>
  );
}

/**
 * The four steps as a progression the reader scrolls through: each step lights
 * up as the strip rises, and from `lg`, where they sit in a row, the line to
 * the next one fills on the way. Scrolling back up undoes it. Under reduced
 * motion `useScrollProgress` starts finished, so every step is simply done.
 */
function StepsProgress() {
  const { ref, progress } = useScrollProgress<HTMLOListElement>();
  // Where the progression is, in steps: 0 is the first lit, STEPS.length - 1
  // the last. The first lights the moment the strip starts to move.
  const at = progress * (STEPS.length - 1);
  const started = progress > 0;

  return (
    <ol
      ref={ref}
      className={`${TILE} grid grid-cols-1 gap-4 sm:grid-cols-2 lg:flex lg:items-center lg:gap-3`}
    >
      {STEPS.map((step, index) => {
        const lit = started && at >= index - 0.001;
        // How much of the line from this step to the next is filled.
        const fill = Math.min(1, Math.max(0, at - index));
        return (
          <li key={step.name} className="flex items-center gap-3 lg:flex-1">
            <CircleCheck
              size={22}
              strokeWidth={1.8}
              className={cn(
                'shrink-0 transition-[color,scale] duration-500 ease-reveal',
                lit
                  ? 'scale-100 text-primary-soft drop-shadow-[0_0_6px_rgba(210,232,221,0.55)]'
                  : 'scale-90 text-white/25',
              )}
              aria-hidden
            />
            <div className="min-w-0">
              <div
                className={cn(
                  'text-[14.5px] font-semibold transition-colors duration-500',
                  lit ? 'text-white' : 'text-white/45',
                )}
              >
                {step.name}
              </div>
              <div
                className={cn(
                  'text-[12.5px] transition-colors duration-500',
                  lit ? 'text-white/60' : 'text-white/35',
                )}
              >
                {step.detail}
              </div>
            </div>
            {index < STEPS.length - 1 && (
              <span
                aria-hidden
                className="relative ml-auto hidden h-px min-w-6 flex-1 overflow-hidden bg-line-dark lg:block"
              >
                <span
                  className="absolute inset-y-0 left-0 w-full origin-left bg-primary-soft"
                  style={{ transform: `scaleX(${fill})` }}
                />
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}
