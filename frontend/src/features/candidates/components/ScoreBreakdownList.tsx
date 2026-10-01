import { TriangleAlert } from 'lucide-react';
import type { ScoreBreakdown, ScorePart } from '@/types';

/**
 * The CV score part by part (2026-10-02): what each part was worth for this
 * opening and what the CV earned of it, then the flags that sit beside the
 * score and never in it. The items and quotes behind each part are on the CV
 * screening tab.
 */

const PART_LABEL: Record<ScorePart, string> = {
  must_have_skills: 'Must-have skills',
  relevant_experience: 'Relevant experience',
  role_match: 'Role match',
  nice_to_have_skills: 'Nice-to-have skills',
  domain: 'Domain',
  education_certifications: 'Education and certifications',
  achievements_projects: 'Achievements and projects',
};

export function ScoreBreakdownList({ breakdown }: { breakdown: ScoreBreakdown }) {
  const parts = (Object.keys(PART_LABEL) as ScorePart[]).filter(
    (part) => breakdown.parts[part]?.weight > 0,
  );
  return (
    <div className="mt-4">
      <h3 className="mb-2 text-[12px] font-semibold text-ink">Score: {breakdown.total}/100</h3>
      <ul className="flex flex-col gap-1.5">
        {parts.map((part) => {
          const { weight, points } = breakdown.parts[part];
          return (
            <li key={part} className="text-[12.5px] text-ink-body">
              <div className="flex items-center justify-between gap-3">
                <span>{PART_LABEL[part]}</span>
                <span className="font-medium tabular-nums">
                  {points}/{weight}
                </span>
              </div>
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-muted" aria-hidden>
                <div
                  className="h-full rounded-full bg-primary"
                  style={{ width: `${weight ? (points / weight) * 100 : 0}%` }}
                />
              </div>
            </li>
          );
        })}
      </ul>
      {breakdown.flags.length > 0 && (
        <ul className="mt-3 flex flex-col gap-1">
          {breakdown.flags.map((flag) => (
            <li key={flag} className="flex items-start gap-2 text-[12px] text-review">
              <TriangleAlert size={13} strokeWidth={2} aria-hidden className="mt-[2px] shrink-0" />
              {flag}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
