import { Sparkles } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { Revealable } from '@/components/ui/Revealable';
import type { AchievementKind, ParsedCandidate, ProjectRole } from '@/types';

/**
 * What the CV shows beyond the opening's requirements (T38): the projects the
 * candidate describes, their own part in each, and what they did beyond the
 * job.
 *
 * **It decides nothing, and says so.** The screening above is the rules and
 * the requirements; this is what a recruiter reads for next. Nothing here is
 * scored or ranked — how big or impressive a project is stays the HR's call
 * (D16), which is why every line carries the CV's own words.
 *
 * Absent entirely when there is nothing to show — a CV with no projects, or
 * one read before highlights existed. An empty "Highlights" heading would read
 * as a verdict on the candidate.
 */

const ROLE_LABEL: Record<ProjectRole, string> = {
  LED: 'Led it',
  BUILT: 'Built it',
  CONTRIBUTED: 'Part of the team',
};

/** The CV's words without the list marker it wrote them under: "- Led the
 * rebuild" is a bullet point, and inside quotation marks the dash reads as a
 * typo. The words themselves are untouched. */
function quoted(evidence: string): string {
  return evidence.replace(/^\s*[-•*–]\s+/, '');
}

const KIND_LABEL: Record<AchievementKind, string> = {
  HACKATHON: 'Hackathon',
  OPEN_SOURCE: 'Open source',
  AWARD: 'Award',
  PUBLICATION: 'Publication',
  OTHER: 'Other',
};

export function HighlightsCard({ candidate }: { candidate: ParsedCandidate }) {
  const { projects, achievements } = candidate;
  if (projects.length === 0 && achievements.length === 0) return null;

  return (
    <Card className="mb-4 p-4 sm:p-6">
      <div className="mb-1 flex items-center gap-2">
        <Sparkles size={15} strokeWidth={1.75} aria-hidden className="text-ink-subtle" />
        <h2 className="text-[13px] font-medium text-ink">Highlights</h2>
      </div>
      <p className="mb-5 text-[12px] text-ink-muted">
        What the CV says beyond the requirements, in its own words. It does not change the
        screening.
      </p>

      {projects.length > 0 && (
        <section className="mb-5 last:mb-0">
          <h3 className="mb-2.5 text-[11px] tracking-[0.4px] text-ink-subtle uppercase">
            Projects
          </h3>
          <ul className="flex flex-col gap-4">
            {projects.map((project) => (
              <li key={`${project.name}-${project.evidence}`} className="min-w-0">
                {/* The CV's words behind the arrow on the name (T39.5). */}
                <Revealable
                  detail={quoted(project.evidence)}
                  label={
                    <span>
                      <span className="text-[13px] font-medium text-ink">{project.name}</span>
                      {project.role && (
                        <span className="ml-2 rounded-sm bg-surface-muted px-1.5 py-0.5 text-[11px] whitespace-nowrap text-ink-body">
                          {ROLE_LABEL[project.role]}
                        </span>
                      )}
                    </span>
                  }
                >
                  {(project.scale || project.outcome) && (
                    <p className="mt-0.5 text-[12.5px] leading-[1.55] text-ink-body">
                      {[project.scale, project.outcome].filter(Boolean).join(' · ')}
                    </p>
                  )}
                  {project.technologies.length > 0 && (
                    <p className="mt-0.5 text-[12px] text-ink-subtle">
                      {project.technologies.join(', ')}
                    </p>
                  )}
                </Revealable>
              </li>
            ))}
          </ul>
        </section>
      )}

      {achievements.length > 0 && (
        <section>
          <h3 className="mb-2.5 text-[11px] tracking-[0.4px] text-ink-subtle uppercase">
            Achievements
          </h3>
          <ul className="flex flex-col gap-3">
            {achievements.map((achievement) => (
              <li key={`${achievement.kind}-${achievement.evidence}`} className="min-w-0">
                {/* Often the description *is* the quote, word for word; then
                    there is nothing more to open, and no arrow. */}
                <Revealable
                  detail={
                    achievement.evidence !== achievement.description
                      ? quoted(achievement.evidence)
                      : null
                  }
                  label={
                    <span>
                      <span className="mr-2 rounded-sm bg-surface-muted px-1.5 py-0.5 text-[11px] whitespace-nowrap text-ink-body">
                        {KIND_LABEL[achievement.kind]}
                      </span>
                      <span className="text-[13px] text-ink">{achievement.description}</span>
                    </span>
                  }
                />
              </li>
            ))}
          </ul>
        </section>
      )}
    </Card>
  );
}
