import { TriangleAlert } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import type { ScoreBreakdown, ScorePart } from '@/types';

/**
 * The CV score part by part (2026-10-02): what each part was worth for this
 * opening and what the CV earned of it, then the flags that sit beside the
 * score and never in it. The items and quotes behind each part are on the CV
 * screening tab.
 *
 * Its own card under the AI recommendation (2026-10-02). The bars grow from
 * empty when the card comes into view, each a beat after the one above, so
 * the eye reads them top to bottom; held still for reduced motion.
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

export function ScoreBreakdownList({
  breakdown,
  className,
}: {
  breakdown: ScoreBreakdown;
  className?: string;
}) {
  const parts = (Object.keys(PART_LABEL) as ScorePart[]).filter(
    (part) => breakdown.parts[part]?.weight > 0,
  );
  const [ref, seen] = useGrownWhenSeen();
  return (
    <Card ref={ref} className={cn('p-4 sm:p-5', className)}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-[13.5px] font-semibold text-ink">CV score</h2>
        <span className="text-[13.5px] font-semibold text-ink tabular-nums">
          Score: {breakdown.total}/100
        </span>
      </div>
      <ul className="flex flex-col gap-2.5">
        {parts.map((part, index) => {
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
                  className="h-full rounded-full bg-primary transition-[width] duration-700 ease-out motion-reduce:transition-none"
                  style={{
                    width: seen ? `${weight ? (points / weight) * 100 : 0}%` : '0%',
                    transitionDelay: `${index * 80}ms`,
                  }}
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
    </Card>
  );
}

/** Whether the element has come into view yet, once. Without an observer
 * (an old browser, a test), it counts as seen on the next frame. */
function useGrownWhenSeen() {
  const ref = useRef<HTMLDivElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const node = ref.current;
    if (!node || typeof IntersectionObserver === 'undefined') {
      const frame = requestAnimationFrame(() => setSeen(true));
      return () => cancelAnimationFrame(frame);
    }
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry?.isIntersecting) {
          setSeen(true);
          observer.disconnect();
        }
      },
      { threshold: 0.2 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return [ref, seen] as const;
}
