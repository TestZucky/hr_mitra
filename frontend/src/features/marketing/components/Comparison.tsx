import { Check, Clock, Zap } from 'lucide-react';
import { SectionHeading } from './SectionHeading';

const TRADITIONAL = [
  '100 resumes arrive in your inbox',
  'Open each one individually',
  'Read every resume for 5–7 minutes',
  'Compare candidates from memory',
  'Build a rough shortlist',
  'Second-guess your picks',
  'A week later — role still unfilled',
];

const HR_MITRA = [
  'Set job requirements once',
  'Upload all CVs in bulk',
  'Pre-screening runs automatically',
  'Every resume scored and ranked',
  'Review your shortlist — PASS / REVIEW / REJECT',
  'Interview only the strongest candidates',
];

export function Comparison() {
  return (
    <section
      id="comparison"
      className="scroll-mt-15 border-y border-line-soft bg-surface-muted px-5 py-14 md:px-8 md:py-22"
    >
      <div className="mx-auto max-w-[1100px]">
        <SectionHeading
          label="Before vs. After"
          title="The old way vs. the HR Mitra way"
          lead="See what changes when pre-screening happens automatically."
          className="mb-13"
        />

        <div className="grid gap-5 lg:grid-cols-2">
          <article className="rounded-[14px] border border-line bg-surface p-6 md:p-8">
            <div className="mb-7 flex items-center gap-2">
              <div className="size-2 rounded-full bg-ink-faint" />
              <h3 className="text-[11px] font-bold tracking-[0.8px] text-ink-subtle uppercase">
                Traditional screening
              </h3>
            </div>
            <ol>
              {TRADITIONAL.map((step, index) => (
                <li
                  key={step}
                  className={`flex items-start gap-3 py-2.5 ${
                    index < TRADITIONAL.length - 1 ? 'border-b border-line-soft' : ''
                  }`}
                >
                  <span className="mt-px flex size-[22px] shrink-0 items-center justify-center rounded-full bg-neutral-tint text-[10.5px] font-bold text-ink-subtle">
                    {index + 1}
                  </span>
                  <span className="text-[14px] leading-[1.5] text-ink-muted">{step}</span>
                </li>
              ))}
            </ol>
            <p className="mt-5 flex items-center gap-2 rounded-lg border border-reject-line bg-reject-tint px-4 py-3">
              <Clock size={15} strokeWidth={1.75} className="shrink-0 text-reject" />
              <span className="text-[14px] font-semibold text-reject">~10–12 hours per role</span>
              <span className="text-[12px] text-reject/75">of uninterrupted reading</span>
            </p>
          </article>

          <article className="rounded-[14px] border-2 border-primary bg-surface p-6 shadow-[0_4px_28px_rgba(26,107,74,0.09)] md:p-8">
            <div className="mb-7 flex items-center gap-2">
              <div className="size-2 rounded-full bg-primary" />
              <h3 className="text-[11px] font-bold tracking-[0.8px] text-primary uppercase">
                HR Mitra
              </h3>
            </div>
            <ol>
              {HR_MITRA.map((step, index) => (
                <li
                  key={step}
                  className={`flex items-start gap-3 py-2.5 ${
                    index < HR_MITRA.length - 1 ? 'border-b border-line-soft' : ''
                  }`}
                >
                  <span className="mt-px flex size-[22px] shrink-0 items-center justify-center rounded-full bg-primary-tint">
                    <Check size={12} strokeWidth={2.5} className="text-primary" />
                  </span>
                  <span className="text-[14px] leading-[1.5] text-ink">{step}</span>
                </li>
              ))}
            </ol>
            <p className="mt-5 flex items-center gap-2 rounded-lg border border-pass-line bg-primary-tint px-4 py-3">
              <Zap size={15} strokeWidth={1.75} className="shrink-0 text-primary" />
              <span className="text-[14px] font-semibold text-primary">~30 minutes per role</span>
              <span className="text-[12px] text-primary/75">to review your shortlist</span>
            </p>
          </article>
        </div>
      </div>
    </section>
  );
}
