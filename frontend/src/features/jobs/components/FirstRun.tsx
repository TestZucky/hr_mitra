import { ArrowRight, FileUp, ListChecks, Sparkles, Upload } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import { Button } from '@/components/ui/Button';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card } from '@/components/ui/Card';
import { Textarea } from '@/components/ui/FormControls';
import { paths } from '@/routes/paths';

/**
 * The screen an account sees exactly once: no openings, nothing to list.
 *
 * **It does the first step rather than pointing at it.** What was here was a
 * centred icon, a sentence and a button to a six-field form — the pattern that
 * makes a new account's first screen the emptiest one in the product. The job
 * description is the biggest thing an opening needs and the only one nobody has
 * to look up, so the box that takes it is on this page, and "Continue" carries
 * what was typed into the form with that field already answered.
 *
 * **One action, one way out.** Paste, or say you have the JD as a file. Role
 * templates, a sample opening and a tour were all considered and left out: each
 * is a second thing to choose between on the screen where somebody has not yet
 * done the first.
 *
 * **The preview is a drawing, and says so.** Seeded sample rows in the real
 * table would be data this account does not have, and the whole promise here is
 * that the decisions are about CVs you sent. So it is muted, labelled, and
 * `aria-hidden` — everything it shows is in the sentence above it.
 */

/** Three rows of what a screened list looks like. Names invented on purpose and
 * never presented as this account's: the panel is captioned as an example. */
const EXAMPLE_ROWS = [
  { name: 'Karan Mehta', note: '7 yrs Python, Pune, all 5 requirements met', verdict: 'PASS' },
  {
    name: 'Neha Joshi',
    note: 'Strong on Django, no Kubernetes anywhere in the CV',
    verdict: 'REVIEW',
  },
  { name: 'Amit Patel', note: '2 yrs against the 5 the role asks for', verdict: 'REJECT' },
] as const;

const VERDICT_STYLES: Record<string, string> = {
  PASS: 'bg-pass-tint text-pass',
  REVIEW: 'bg-review-tint text-review',
  REJECT: 'bg-reject-tint text-reject',
};

const STEPS = [
  { icon: FileUp, title: 'Describe the role', body: 'Paste the JD, or attach the document.' },
  { icon: Upload, title: 'Drop in the CVs', body: 'A folder at a time, PDF or Word.' },
  {
    icon: ListChecks,
    title: 'Read the decisions',
    body: 'With the lines from the CV behind each.',
  },
] as const;

export function FirstRun() {
  const navigate = useNavigate();
  const [description, setDescription] = useState('');

  const start = (event: FormEvent) => {
    event.preventDefault();
    if (!description.trim()) return;
    // Handed over rather than saved: the opening does not exist yet — it needs
    // a title and a pay band too — so this carries the answer somebody has
    // already given into the form that asks for the rest.
    navigate(paths.createJob, { state: { description: description.trim() } });
  };

  return (
    <div className="mx-auto max-w-[1100px]">
      <header className="mb-8 max-w-[62ch]">
        <span className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-primary-tint px-2.5 py-1 text-[12px] font-medium text-primary">
          <Sparkles size={13} strokeWidth={2} aria-hidden /> Let's set up your first opening
        </span>
        <h1 className="text-[30px] leading-[1.15] font-semibold tracking-[-0.9px] text-ink sm:text-[34px]">
          Screen a hundred CVs without reading a hundred CVs.
        </h1>
        <p className="mt-3 text-[15px] leading-[1.65] text-ink-muted">
          Start with the job description for the role you are hiring for. Every CV you send to it is
          read against those requirements and comes back with a decision — and the lines out of the
          CV that produced it.
        </p>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,0.8fr)]">
        {/* `min-w-0` on both columns: a grid item will not shrink below its
            min-content without it, and the example rows below do not wrap —
            which is 70px of horizontal scroll on a phone. */}
        <Card className="min-w-0 p-5 sm:p-6">
          <form onSubmit={start}>
            <label htmlFor="first-jd" className="mb-1.5 block text-[14px] font-semibold text-ink">
              Paste the job description
            </label>
            <p className="mb-3 text-[13px] leading-[1.6] text-ink-muted">
              However it is written — a polished post or the notes you sent the team. We read the
              requirements out of it and show you what we found before anything is screened.
            </p>
            <Textarea
              id="first-jd"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder={
                'Senior Backend Engineer\n\n5+ years building APIs in Python. PostgreSQL, Docker, some Kubernetes. Pune, hybrid…'
              }
              className="h-56"
            />

            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button type="submit" disabled={!description.trim()}>
                Continue <ArrowRight size={15} strokeWidth={2} aria-hidden />
              </Button>
              {/* The one way out, and not a second call to action: the form it
                  leads to is where the file field lives. */}
              <Link to={paths.createJob} className={buttonStyles({ variant: 'quiet' })}>
                I have it as a PDF or Word file
              </Link>
            </div>
          </form>
        </Card>

        <div className="min-w-0">
          <div className="mb-2.5 flex items-center gap-2">
            <span className="text-[11px] font-semibold tracking-[0.5px] text-ink-subtle uppercase">
              What comes back
            </span>
            <span className="rounded-sm bg-surface-muted px-1.5 py-0.5 text-[10.5px] font-medium text-ink-subtle">
              Example
            </span>
          </div>
          {/* Decorative: every word of it is in the paragraph above, so a
              screen reader is not read a table of people who do not exist. */}
          <Card aria-hidden className="divide-y divide-line-soft overflow-hidden select-none">
            {EXAMPLE_ROWS.map((row) => (
              <div key={row.name} className="flex min-w-0 items-center gap-3 px-4 py-3.5">
                <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary-soft text-[11px] font-semibold text-primary">
                  {row.name
                    .split(' ')
                    .map((part) => part[0])
                    .join('')}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[13px] font-medium text-ink">
                    {row.name}
                  </span>
                  <span className="block truncate text-[12px] text-ink-muted">{row.note}</span>
                </span>
                <span
                  className={`shrink-0 rounded-sm px-1.5 py-0.5 text-[10px] font-bold ${VERDICT_STYLES[row.verdict]}`}
                >
                  {row.verdict}
                </span>
              </div>
            ))}
          </Card>

          <ol className="mt-6 grid gap-4 sm:grid-cols-3 lg:grid-cols-1">
            {STEPS.map(({ icon: Icon, title, body }, index) => (
              <li key={title} className="flex gap-3">
                <span className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-control bg-surface-muted text-ink-subtle">
                  <Icon size={14} strokeWidth={1.75} aria-hidden />
                </span>
                <span className="min-w-0">
                  <span className="block text-[13px] font-medium text-ink">
                    {index + 1}. {title}
                  </span>
                  <span className="block text-[12.5px] leading-[1.55] text-ink-muted">{body}</span>
                </span>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </div>
  );
}
