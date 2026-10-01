import { Input, NumberField, Select, Textarea } from '@/components/ui/FormControls';
import type { EmploymentType, RoleProfile, Seniority } from '@/types';

/**
 * What the role is, beside what it requires (2026-10-02): responsibilities,
 * education, domain, seniority and the rest, read from the JD with the
 * requirements. Shown with the job summary, and corrected with it while the
 * opening is a draft. The CV score and the AI phone screen read it.
 */

const SENIORITY_LABEL: Record<Seniority, string> = {
  JUNIOR: 'Junior',
  MID: 'Mid-level',
  SENIOR: 'Senior',
  LEAD: 'Lead',
};

const EMPLOYMENT_LABEL: Record<EmploymentType, string> = {
  FULL_TIME: 'Full-time',
  PART_TIME: 'Part-time',
  CONTRACT: 'Contract',
  INTERNSHIP: 'Internship',
};

/** The profile as facts on a line, then the duties as a list. Nothing for a
 * profile the JD said nothing about. */
export function RoleProfileView({ profile }: { profile: RoleProfile | null }) {
  if (!profile) return null;
  const facts = [
    profile.seniority && SENIORITY_LABEL[profile.seniority],
    profile.employmentType && EMPLOYMENT_LABEL[profile.employmentType],
    profile.experienceMaxYears !== null && `Up to ${profile.experienceMaxYears} years`,
    profile.domain && `Domain: ${profile.domain}`,
    profile.education && `Education: ${profile.education}`,
    profile.languages.length > 0 && `Languages: ${profile.languages.join(', ')}`,
    profile.maxNoticeDays !== null &&
      (profile.maxNoticeDays === 0
        ? 'Immediate joiners'
        : `Notice up to ${profile.maxNoticeDays} days`),
  ].filter(Boolean) as string[];
  if (facts.length === 0 && profile.responsibilities.length === 0) return null;

  return (
    <div className="mt-5 border-t border-line pt-4">
      <h3 className="text-[12px] font-semibold tracking-[0.02em] text-ink-muted uppercase">
        About the role
      </h3>
      {facts.length > 0 && (
        <p className="mt-2 text-[13px] leading-[1.6] text-ink">{facts.join(' · ')}</p>
      )}
      {profile.responsibilities.length > 0 && (
        <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px] leading-[1.6] text-ink-body">
          {profile.responsibilities.map((duty) => (
            <li key={duty}>{duty}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** The same profile, to correct before publishing. */
export function RoleProfileEditor({
  profile,
  onChange,
}: {
  profile: RoleProfile;
  onChange: (profile: RoleProfile) => void;
}) {
  const set = (change: Partial<RoleProfile>) => onChange({ ...profile, ...change });
  const label = 'mb-1 block text-[12px] font-medium text-ink-muted';

  return (
    <fieldset className="mt-6 border-t border-line pt-4">
      <legend className="text-[12px] font-semibold tracking-[0.02em] text-ink-muted uppercase">
        About the role
      </legend>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <label>
          <span className={label}>Seniority</span>
          <Select
            value={profile.seniority ?? ''}
            onChange={(event) =>
              set({ seniority: (event.target.value || null) as Seniority | null })
            }
          >
            <option value="">Not said</option>
            {Object.entries(SENIORITY_LABEL).map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </Select>
        </label>
        <label>
          <span className={label}>Employment type</span>
          <Select
            value={profile.employmentType ?? ''}
            onChange={(event) =>
              set({ employmentType: (event.target.value || null) as EmploymentType | null })
            }
          >
            <option value="">Not said</option>
            {Object.entries(EMPLOYMENT_LABEL).map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </Select>
        </label>
        <label>
          <span className={label}>Experience, at most (years)</span>
          <NumberField
            value={profile.experienceMaxYears === null ? '' : String(profile.experienceMaxYears)}
            onValueChange={(value) => set({ experienceMaxYears: value ? Number(value) : null })}
            max={60}
            decimals={1}
            placeholder="No upper limit"
          />
        </label>
        <label>
          <span className={label}>Longest notice accepted (days)</span>
          <NumberField
            value={profile.maxNoticeDays === null ? '' : String(profile.maxNoticeDays)}
            onValueChange={(value) => set({ maxNoticeDays: value ? Number(value) : null })}
            max={180}
            decimals={0}
            placeholder="Not said"
          />
        </label>
        <label>
          <span className={label}>Domain</span>
          <Input
            value={profile.domain ?? ''}
            onChange={(event) => set({ domain: event.target.value || null })}
            placeholder="e.g. FinTech"
          />
        </label>
        <label>
          <span className={label}>Education</span>
          <Input
            value={profile.education ?? ''}
            onChange={(event) => set({ education: event.target.value || null })}
            placeholder="e.g. Bachelor's in Computer Science"
          />
        </label>
        <label className="sm:col-span-2">
          <span className={label}>Spoken languages, comma-separated</span>
          <Input
            value={profile.languages.join(', ')}
            onChange={(event) =>
              set({
                languages: event.target.value
                  .split(',')
                  .map((text) => text.trim())
                  .filter(Boolean),
              })
            }
            placeholder="e.g. English, Hindi"
          />
        </label>
        <label className="sm:col-span-2">
          <span className={label}>Responsibilities, one per line (up to 8)</span>
          <Textarea
            rows={5}
            value={profile.responsibilities.join('\n')}
            onChange={(event) => set({ responsibilities: event.target.value.split('\n') })}
            placeholder="e.g. Build and maintain REST APIs"
          />
        </label>
      </div>
    </fieldset>
  );
}
