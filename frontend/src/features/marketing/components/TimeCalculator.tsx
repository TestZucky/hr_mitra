import { useId, useState } from 'react';
import { funnel, totalMinutes } from '../timeModel';
import { CtaButton } from './CtaButton';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';

const MIN_RESUMES = 10;
const MAX_RESUMES = 500;

function formatMinutes(minutes: number): string {
  if (minutes === 0) return 'None';
  return minutes < 60 ? `${minutes}m` : `${(minutes / 60).toFixed(1)}h`;
}

export function TimeCalculator() {
  const [resumes, setResumes] = useState(100);
  const sliderId = useId();

  // The funnel, stage by stage rather than one lump: the reading is only the
  // part people already know about. It is summed rather than shown, the stage
  // table that used to sit here buried the one number the reader came for.
  // The assumptions are in `timeModel.ts`.
  const stages = funnel(resumes);
  const manualMinutes = totalMinutes(stages, 'manual');
  const mitraMinutes = totalMinutes(stages, 'mitra');
  const savedHours = ((manualMinutes - mitraMinutes) / 60).toFixed(1);

  return (
    <section className="px-5 py-14 md:px-8 md:py-22">
      <div className="mx-auto max-w-[700px]">
        <Reveal>
          <SectionHeading
            label="Time Calculator"
            title={
              <>
                How much time are you losing <br className="hidden md:inline" />
                to resume screening?
              </>
            }
            lead="Reading, calling, deciding. The whole funnel for one role, not just the pile of CVs."
            center
          />
        </Reveal>

        <Reveal delay={120}>
          <div className="mt-11 rounded-2xl border border-line bg-surface p-6 md:p-11">
            <div className="mb-8">
              <div className="mb-3.5 flex items-baseline justify-between gap-4">
                <label htmlFor={sliderId} className="text-[14px] font-medium text-ink-strong">
                  Resumes you screen per role
                </label>
                <div className="flex shrink-0 items-baseline gap-1">
                  <span className="text-[36px] font-bold tracking-[-1.5px] text-ink-strong tabular-nums">
                    {resumes}
                  </span>
                  <span className="text-[14px] text-ink-subtle">CVs</span>
                </div>
              </div>
              <input
                id={sliderId}
                type="range"
                min={MIN_RESUMES}
                max={MAX_RESUMES}
                step={5}
                value={resumes}
                onChange={(event) => setResumes(Number(event.target.value))}
                className="h-1 w-full cursor-pointer accent-primary"
              />
              <div className="mt-2 flex justify-between text-[11px] text-ink-faint">
                <span>{MIN_RESUMES} resumes</span>
                <span>{MAX_RESUMES} resumes</span>
              </div>
            </div>

            <div className="mb-6 grid grid-cols-2 gap-3.5">
              <div className="rounded-[10px] border border-reject-line bg-reject-tint p-5">
                <div className="mb-2.5 text-[10px] font-bold tracking-[0.6px] text-reject/80 uppercase">
                  Manual screening
                </div>
                <div className="text-[28px] leading-none font-bold tracking-[-1.5px] text-reject tabular-nums md:text-[36px]">
                  {formatMinutes(manualMinutes)}
                </div>
                <div className="mt-1.5 text-[12px] text-reject/75">of your own time, per role</div>
              </div>
              <div className="rounded-[10px] border border-pass-line bg-primary-tint p-5">
                <div className="mb-2.5 text-[10px] font-bold tracking-[0.6px] text-primary uppercase">
                  With HR Mitra
                </div>
                <div className="text-[28px] leading-none font-bold tracking-[-1.5px] text-primary tabular-nums md:text-[36px]">
                  {formatMinutes(mitraMinutes)}
                </div>
                <div className="mt-1.5 text-[12px] text-primary/75">
                  setup, reviews and decisions
                </div>
              </div>
            </div>

            {/* Announced, because the numbers above change under a screen reader
                without anything saying so. */}
            <p
              aria-live="polite"
              className="mb-6 rounded-lg bg-surface-muted px-4.5 py-3.5 text-center text-[15px] leading-[1.5] text-ink-strong"
            >
              You get back approximately{' '}
              <strong className="text-primary">{savedHours} hours</strong> per role, across reading,
              calling and comparing.
            </p>

            <CtaButton className="w-full justify-center" />
          </div>
        </Reveal>
      </div>
    </section>
  );
}
