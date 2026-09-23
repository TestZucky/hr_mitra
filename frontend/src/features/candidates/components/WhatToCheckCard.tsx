import { CircleCheck, CircleHelp, ClipboardList, X } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import type { Requirement, RequirementKind, Screening } from '@/types';

/**
 * What is still open about this candidate, and what to ask them about it.
 *
 * **The questions are built, not invented.** Each one is composed from two
 * things the product already knows for certain: the requirement the opening
 * asks for, in the opening's own words, and whether the screening found it
 * absent from the CV or merely unsettled by it. Nothing here is a model's
 * guess at a good interview question, because a guess that reads well is
 * exactly what would make somebody stop checking the parts that *are*
 * evidence — and this card sits under a list of quotes from the CV.
 *
 * **The kind of requirement picks the wording.** "Do you hold it, or an
 * equivalent?" is the right question about a certification and a nonsense one
 * about a location. The kinds live on the opening rather than on the
 * screening, so they are matched back by label; anything that does not match
 * falls back to a question that is true of any requirement rather than to
 * silence.
 *
 * **Unsettled comes before absent.** "The CV does not say" is the one a
 * conversation actually resolves — the candidate may well have it and simply
 * not have written it down. Absent is likelier to be a real gap, and is worth
 * confirming rather than assuming.
 *
 * Matched requirements are deliberately left out: they have evidence, they are
 * quoted on the screening card above, and a checklist that included them would
 * be a list of things not to bother asking about.
 */

type Openness = 'unsettled' | 'absent';

const TONES: Record<Openness, { icon: typeof CircleHelp; tone: string; why: string }> = {
  unsettled: {
    icon: CircleHelp,
    tone: 'text-review',
    why: 'The CV mentions it but does not say enough to settle it.',
  },
  absent: {
    icon: X,
    tone: 'text-reject',
    why: 'Nothing in the CV covers it.',
  },
};

/**
 * What to ask, given what kind of thing is open and why.
 *
 * Two questions where two earn their place: the first establishes the fact,
 * the second tests whether it goes any deeper than the answer to the first.
 * One where a second would be padding — there is no follow-up to "can you work
 * from Pune".
 */
const QUESTIONS: Record<
  RequirementKind | 'UNKNOWN',
  Record<Openness, (label: string) => string[]>
> = {
  SKILL: {
    unsettled: (label) => [
      `The CV names ${label} but not what you did with it — talk me through the last thing you built with it.`,
      `Which parts of that were yours, and which belonged to someone else on the team?`,
    ],
    absent: (label) => [
      `Nothing in the CV mentions ${label}. Have you used it, and on what?`,
      `If not, what is the nearest thing you have worked with, and how long would you need?`,
    ],
  },
  EXPERIENCE: {
    unsettled: (label) => [
      `The CV does not make ${label} clear. Which roles does that time come from?`,
      `What were you actually responsible for in the most recent of them?`,
    ],
    absent: (label) => [
      `The CV does not show ${label}. How would you describe your experience there?`,
      `What is the largest thing you have built or run of that kind?`,
    ],
  },
  LOCATION: {
    unsettled: (label) => [
      `The CV does not settle where you are based. Does ${label} work for you, and from when?`,
    ],
    absent: (label) => [`This opening is ${label}. Is that something you can do?`],
  },
  CERTIFICATION: {
    unsettled: (label) => [
      `The CV mentions ${label} but not when — is it current?`,
      `What did you have to do to keep it?`,
    ],
    absent: (label) => [
      `The CV does not list ${label}. Do you hold it, or something equivalent?`,
      `If not, is it something you would be willing to take?`,
    ],
  },
  UNKNOWN: {
    unsettled: (label) => [`The CV does not settle ${label}. Can you talk me through it?`],
    absent: (label) => [`Nothing in the CV covers ${label}. What is your experience with it?`],
  },
};

interface WhatToCheckCardProps {
  screening: Screening | null;
  /** The opening's own list, for the kind of each requirement. Absent while it
   * is being fetched, or when the fetch failed — the questions fall back to
   * the wording that is true of anything rather than the card disappearing. */
  requirements?: Requirement[];
}

export function WhatToCheckCard({ screening, requirements = [] }: WhatToCheckCardProps) {
  // Nothing has been screened yet, so nothing has been found open. An empty
  // checklist over a CV nobody has read would be a claim.
  if (screening === null) return null;

  const kindOf = (label: string): RequirementKind | 'UNKNOWN' =>
    requirements.find((requirement) => requirement.label === label)?.kind ?? 'UNKNOWN';

  const points = [
    ...screening.uncertainRequirements.map((item) => ({
      label: item.label,
      openness: 'unsettled' as const,
    })),
    ...screening.missingRequirements.map((item) => ({
      label: item.label,
      openness: 'absent' as const,
    })),
  ];

  return (
    <Card className="mb-4 p-4 sm:p-6">
      <div className="mb-1 flex items-center gap-2">
        <ClipboardList size={15} strokeWidth={1.75} aria-hidden className="text-ink-subtle" />
        <h2 className="text-[13px] font-medium text-ink">What to check</h2>
      </div>

      {points.length === 0 ? (
        <p className="flex items-start gap-2 text-[13px] leading-[1.6] text-ink-muted">
          <CircleCheck
            size={15}
            strokeWidth={1.75}
            aria-hidden
            className="mt-0.5 shrink-0 text-pass"
          />
          Everything this opening asks for was found in the CV, with the words behind it. Nothing
          here is outstanding.
        </p>
      ) : (
        <>
          <p className="mb-5 text-[12px] text-ink-muted">
            The screening could not settle these from the CV alone. They are what a conversation is
            for.
          </p>
          <ol className="flex flex-col gap-5">
            {points.map(({ label, openness }) => {
              const { icon: Icon, tone, why } = TONES[openness];
              return (
                <li key={`${openness}-${label}`} className="flex items-start gap-2.5">
                  <Icon
                    size={14}
                    strokeWidth={2.5}
                    aria-hidden
                    className={cn('mt-[3px] shrink-0', tone)}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="text-[13px] font-semibold text-ink">{label}</div>
                    <p className="text-[12px] leading-[1.55] text-ink-subtle">{why}</p>
                    <ul className="mt-2 flex flex-col gap-1.5 border-l-2 border-line-soft pl-3">
                      {QUESTIONS[kindOf(label)][openness](label).map((question) => (
                        <li key={question} className="text-[13px] leading-[1.6] text-ink-body">
                          {question}
                        </li>
                      ))}
                    </ul>
                  </div>
                </li>
              );
            })}
          </ol>
        </>
      )}
    </Card>
  );
}
