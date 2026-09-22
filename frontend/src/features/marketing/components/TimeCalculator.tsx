import { useId, useState } from 'react';
import { Link } from 'react-router';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import { Reveal } from './Reveal';
import { SectionHeading } from './SectionHeading';

const MIN_RESUMES = 10;
const MAX_RESUMES = 500;

/*
 * The assumptions behind every number below, in one place so they can be
 * argued with — and deliberately pessimistic about us wherever there was a
 * choice, because a calculator that flatters the product is worth nothing to
 * the person reading it.
 *
 * Read at 6 minutes a CV, the middle of the 5–7 the rest of the page claims.
 * One in ten makes the shortlist — 10 calls out of 100 CVs. Screening calls
 * are costed at 5 minutes each, the worst case for a short screen, and the
 * manual side pays that per call because someone has to dial and sit through
 * every one of them.
 *
 * Our side: 5 minutes to set the role up and upload, matching the "under 5
 * minutes" promise in How It Works; nothing for the calls, which run without
 * anyone watching; 2 minutes a candidate at the end, reading a ranked verdict
 * with its evidence and the call summary rather than reconstructing an opinion
 * from notes.
 *
 * At 100 CVs this lands on ~11h against ~25m, which is where the ~10–12 hours
 * and ~30 minutes quoted elsewhere on the page come from. Change a number here
 * and those claims have to change with it.
 */
const MINUTES_PER_RESUME = 6;
const SHORTLIST_SHARE = 0.1;
const MINUTES_PER_CALL = 5;
const MANUAL_DECISION_MINUTES = 3;
const SETUP_MINUTES = 5;
const REVIEW_MINUTES = 2;

function formatMinutes(minutes: number): string {
  if (minutes === 0) return 'None';
  return minutes < 60 ? `${minutes}m` : `${(minutes / 60).toFixed(1)}h`;
}

export function TimeCalculator() {
  const [resumes, setResumes] = useState(100);
  const sliderId = useId();

  const shortlisted = Math.max(1, Math.round(resumes * SHORTLIST_SHARE));

  // The funnel, stage by stage, rather than one lump: the reading is only the
  // part people already know about, and the calls are what actually stretch a
  // shortlist across a week.
  const STAGES = [
    {
      name: 'Read and score every CV',
      manual: resumes * MINUTES_PER_RESUME,
      manualNote: `${resumes} × ${MINUTES_PER_RESUME} min`,
      mitra: SETUP_MINUTES,
      mitraNote: 'set the role up, upload in bulk',
    },
    {
      name: 'Phone screen the shortlist',
      manual: shortlisted * MINUTES_PER_CALL,
      manualNote: `${shortlisted} calls × ${MINUTES_PER_CALL} min`,
      mitra: 0,
      mitraNote: 'AI calls run without you',
    },
    {
      name: 'Compare and decide',
      manual: shortlisted * MANUAL_DECISION_MINUTES,
      manualNote: `${shortlisted} candidates, from memory`,
      mitra: shortlisted * REVIEW_MINUTES,
      mitraNote: `${shortlisted} ranked, with evidence`,
    },
  ];

  const manualMinutes = STAGES.reduce((total, stage) => total + stage.manual, 0);
  const mitraMinutes = STAGES.reduce((total, stage) => total + stage.mitra, 0);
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
              <p className="mt-4 text-[13px] text-ink-muted">
                About one in ten gets through, so{' '}
                <strong className="font-semibold text-ink-strong tabular-nums">
                  {shortlisted}
                </strong>{' '}
                {shortlisted === 1 ? 'candidate reaches' : 'candidates reach'} the call stage.
              </p>
            </div>

            {/* The breakdown carries the arithmetic in the open. A total nobody
                can check is a claim; a total they can add up themselves is an
                argument. */}
            <div className="mb-6 overflow-hidden rounded-[12px] border border-line">
              <div className="grid grid-cols-[1fr_auto_auto] gap-x-3 bg-surface-muted px-4 py-2.5 text-[10px] font-bold tracking-[0.6px] text-ink-subtle uppercase md:gap-x-6 md:px-5">
                <span>Stage</span>
                <span className="w-[68px] text-right md:w-[86px]">Manual</span>
                <span className="w-[68px] text-right md:w-[86px]">HR Mitra</span>
              </div>
              {STAGES.map((stage) => (
                <div
                  key={stage.name}
                  className="grid grid-cols-[1fr_auto_auto] items-start gap-x-3 border-t border-line-soft px-4 py-3.5 md:gap-x-6 md:px-5"
                >
                  <span className="text-[13.5px] leading-[1.45] font-medium text-ink-strong">
                    {stage.name}
                  </span>
                  <span className="w-[68px] text-right md:w-[86px]">
                    <span className="block text-[14px] leading-none font-semibold text-reject tabular-nums">
                      {formatMinutes(stage.manual)}
                    </span>
                    <span className="mt-1 hidden text-[11px] leading-[1.35] text-ink-subtle md:block">
                      {stage.manualNote}
                    </span>
                  </span>
                  <span className="w-[68px] text-right md:w-[86px]">
                    <span className="block text-[14px] leading-none font-semibold text-primary tabular-nums">
                      {formatMinutes(stage.mitra)}
                    </span>
                    <span className="mt-1 hidden text-[11px] leading-[1.35] text-ink-subtle md:block">
                      {stage.mitraNote}
                    </span>
                  </span>
                </div>
              ))}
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
                <div className="mt-1.5 text-[12px] text-primary/75">setup and final review</div>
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

            <Link
              to={paths.signup}
              className={cn(buttonStyles(), 'w-full justify-center py-3 text-[15px] font-semibold')}
            >
              Start Screening Free
            </Link>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
