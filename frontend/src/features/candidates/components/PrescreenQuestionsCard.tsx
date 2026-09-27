import { Loader, MessageSquareText, RefreshCw, Sparkles } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { ReportButton } from '@/features/feedback/ReportButton';
import { ApiError } from '@/lib/api';
import type { ApplicationDetail, PrescreenQuestion, QuestionCategory } from '@/types';
import { writePrescreenQuestions } from '../api';

/**
 * Questions to ask this candidate on a first call.
 *
 * **This candidate's, and only when asked for.** They are written from the CV
 * and the opening together, leaning on what the screening left unsettled, so
 * two people applying for the same job get different first calls. Nothing is
 * written until the HR presses the button: most candidates never reach a
 * call, and a question nobody reads is a model call nobody needed. Grouped
 * into the three parts of the call the HR asked for, in that order.
 *
 * The model answers in the request, so the button waits a few seconds rather
 * than handing the page something to poll. The questions come back on the
 * whole application, which the page installs like a decision.
 */

const PARTS: { category: QuestionCategory; title: string }[] = [
  { category: 'HR', title: 'HR' },
  { category: 'COMMUNICATION', title: 'Communication' },
  // `TECHNICAL` in the API; "role skills" on screen, because the role may be
  // a nurse's or a salesperson's, and the questions are about that job's work.
  { category: 'TECHNICAL', title: 'Role skills' },
];

interface PrescreenQuestionsCardProps {
  applicationId: string;
  /** `null` until the HR has asked for them. */
  questions: PrescreenQuestion[] | null;
  /** The application as it stands with the questions written. */
  onWritten: (application: ApplicationDetail) => void;
}

export function PrescreenQuestionsCard({
  applicationId,
  questions,
  onWritten,
}: PrescreenQuestionsCardProps) {
  const [writing, setWriting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const written = questions !== null && questions.length > 0;

  const write = () => {
    setWriting(true);
    setError(null);
    writePrescreenQuestions(applicationId)
      .then(onWritten)
      .catch((cause: unknown) =>
        setError(cause instanceof ApiError ? cause.message : 'Something went wrong.'),
      )
      .finally(() => setWriting(false));
  };

  return (
    <Card className="mb-4 p-4 sm:p-6">
      <div className="mb-1 flex items-center gap-2">
        <MessageSquareText size={15} strokeWidth={1.75} aria-hidden className="text-ink-subtle" />
        <h2 className="text-[13px] font-medium text-ink">Pre-screening questions</h2>
        {written && (
          <ReportButton topic="PRESCREEN_QUESTIONS" subjectId={applicationId} className="ml-auto" />
        )}
        {written && (
          <Button variant="quiet" size="sm" onClick={write} disabled={writing}>
            {writing ? (
              <Loader size={13} strokeWidth={2} className="animate-spin" />
            ) : (
              <RefreshCw size={13} strokeWidth={2} />
            )}
            Regenerate
          </Button>
        )}
      </div>

      {written ? (
        <>
          <p className="mb-5 text-[12px] text-ink-muted">
            For a first call, written from this candidate&apos;s CV and the opening.
          </p>
          <div className="flex flex-col gap-5">
            {PARTS.map(({ category, title }) => {
              const asked = questions.filter((question) => question.category === category);
              if (asked.length === 0) return null;
              return (
                <section key={category}>
                  <h3 className="mb-2 text-[11px] tracking-[0.4px] text-ink-subtle uppercase">
                    {title}
                  </h3>
                  <ol className="flex list-decimal flex-col gap-2 pl-5 text-[13px] leading-[1.55] text-ink marker:text-ink-subtle">
                    {asked.map((question) => (
                      <li key={question.text}>{question.text}</li>
                    ))}
                  </ol>
                </section>
              );
            })}
          </div>
        </>
      ) : (
        <>
          <p className="mb-3 text-[12.5px] leading-[1.6] text-ink-muted">
            Questions for a first call with this candidate, written from their CV and what the
            screening could not settle.
          </p>
          <Button onClick={write} disabled={writing}>
            {writing ? (
              <Loader size={14} strokeWidth={2} className="animate-spin" />
            ) : (
              <Sparkles size={14} strokeWidth={2} />
            )}
            {writing ? 'Writing questions…' : 'Generate questions'}
          </Button>
        </>
      )}

      {error !== null && (
        <p role="alert" className="mt-3 text-[12px] leading-[1.6] text-review">
          {error}
        </p>
      )}
    </Card>
  );
}
