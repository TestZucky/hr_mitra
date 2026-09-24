import { MessageSquareText } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import type { PrescreenQuestion, QuestionCategory } from '@/types';

/**
 * Questions to ask this candidate on a first call (T39.5).
 *
 * **The opening's, not the candidate's** (T39.4): written once from the
 * opening's title, description and requirements, and the same for everybody
 * it screens — which is what an HR comparing two first calls needs. Grouped
 * into the three parts of the call the HR asked for, in that order.
 *
 * Replaces "What to check", which built a question per requirement the
 * screening left open.
 */

const PARTS: { category: QuestionCategory; title: string }[] = [
  { category: 'HR', title: 'HR' },
  { category: 'COMMUNICATION', title: 'Communication' },
  { category: 'TECHNICAL', title: 'Technical' },
];

interface PrescreenQuestionsCardProps {
  /** `null` until they have been written; `undefined` while the opening is
   * still loading, when the card shows nothing rather than a false "none". */
  questions: PrescreenQuestion[] | null | undefined;
}

export function PrescreenQuestionsCard({ questions }: PrescreenQuestionsCardProps) {
  if (questions === undefined) return null;

  return (
    <Card className="mb-4 p-4 sm:p-6">
      <div className="mb-1 flex items-center gap-2">
        <MessageSquareText size={15} strokeWidth={1.75} aria-hidden className="text-ink-subtle" />
        <h2 className="text-[13px] font-medium text-ink">Pre-screening questions</h2>
      </div>

      {questions === null || questions.length === 0 ? (
        <p className="text-[12.5px] leading-[1.6] text-ink-muted">
          No questions for this opening yet. They are written when its description is read — edit
          and save the description to have them written now.
        </p>
      ) : (
        <>
          <p className="mb-5 text-[12px] text-ink-muted">
            For a first call, written from this opening&apos;s description and requirements.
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
      )}
    </Card>
  );
}
