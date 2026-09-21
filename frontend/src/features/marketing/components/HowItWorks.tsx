import { SectionHeading } from './SectionHeading';

const STEPS = [
  {
    number: 1,
    title: 'Create a job',
    description: 'Set title, salary, location, experience. Upload or paste the JD.',
  },
  {
    number: 2,
    title: 'Upload CVs',
    description: 'Drop up to 50 PDFs at once. HR Mitra queues them automatically.',
  },
  {
    number: 3,
    title: 'Pre-screening runs',
    description: 'Every resume is scored against your requirements in minutes.',
  },
  {
    number: 4,
    title: 'Review shortlist',
    description: 'See candidates ranked PASS / REVIEW / REJECT with evidence.',
  },
];

export function HowItWorks() {
  return (
    <section
      id="how-it-works"
      className="scroll-mt-15 border-y border-line-soft bg-surface-muted px-5 py-14 md:px-8 md:py-22"
    >
      <div className="mx-auto max-w-[1100px]">
        <SectionHeading
          label="How It Works"
          title="Four steps. Done."
          lead="No training, no config, no setup days. Start screening in under 5 minutes."
          center
          className="mb-14"
        />

        <ol className="relative grid grid-cols-2 gap-6 lg:grid-cols-4 lg:gap-0">
          {/*
            The rule joining the four markers. Only drawn once they are in a
            single row — across a two-column grid it would cut through the copy.
          */}
          <div
            aria-hidden
            className="absolute top-5 right-[13%] left-[13%] hidden h-px bg-primary-soft lg:block"
          />

          {STEPS.map((step) => (
            <li key={step.number} className="relative text-center lg:px-5">
              <div className="mx-auto mb-4.5 flex size-10 items-center justify-center rounded-full bg-primary outline-6 outline-surface-muted">
                <span className="text-[14px] font-bold text-white">{step.number}</span>
              </div>
              <h3 className="mb-2 text-[15px] font-semibold tracking-[-0.2px] text-ink-strong">
                {step.title}
              </h3>
              <p className="text-[13px] leading-[1.65] text-ink-muted">{step.description}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
