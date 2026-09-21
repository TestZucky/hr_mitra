import { Clock, FileText, Users, type LucideIcon } from 'lucide-react';
import { SectionHeading } from './SectionHeading';

const PROBLEMS: { number: string; icon: LucideIcon; title: string; body: string }[] = [
  {
    number: '01',
    icon: FileText,
    title: 'Too many resumes',
    body: "A single job post attracts 100–400 applications. Reading every one isn't screening — it's endurance.",
  },
  {
    number: '02',
    icon: Users,
    title: 'Inconsistent decisions',
    body: "By resume #87, you've forgotten resume #12. Fatigue distorts judgment. Good candidates get missed.",
  },
  {
    number: '03',
    icon: Clock,
    title: 'Hours lost before interviews',
    body: "By the time you've shortlisted from 200 CVs, half a week is gone. And the role is still unfilled.",
  },
];

export function Problem() {
  return (
    <section className="px-5 py-14 md:px-8 md:py-22">
      <div className="mx-auto max-w-[1100px]">
        <SectionHeading
          label="The Problem"
          title={
            <>
              Your job is hiring.
              <br className="hidden md:inline" />
              Not reading 200 resumes.
            </>
          }
          lead="Manual resume screening doesn't just take time — it degrades the quality of your shortlist."
          className="mb-13"
        />

        <div className="grid gap-4 md:grid-cols-3">
          {PROBLEMS.map(({ number, icon: Icon, title, body }) => (
            <article key={number} className="rounded-[14px] border border-line bg-surface p-6">
              <div className="mb-5 flex items-start justify-between">
                <span className="text-[32px] leading-none font-extrabold tracking-[-2px] text-line-soft tabular-nums">
                  {number}
                </span>
                <Icon size={18} strokeWidth={1.75} className="text-ink-subtle" aria-hidden />
              </div>
              <h3 className="mb-2.5 text-[16px] font-semibold tracking-[-0.3px] text-ink-strong">
                {title}
              </h3>
              <p className="text-[14px] leading-[1.65] text-ink-muted">{body}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
