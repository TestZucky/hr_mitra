import { Loader, Pencil, Plus, TriangleAlert, X } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Card, CardHeader } from '@/components/ui/Card';
import { Input, NumberField, Select } from '@/components/ui/FormControls';
import { ReportButton } from '@/features/feedback/ReportButton';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import type { JobStatus, Necessity, Requirement, RequirementKind, RoleProfile } from '@/types';
import { MAX_REQUIREMENT_YEARS } from '../constants';
import { useRequirements } from '../useRequirements';
import { cleanProfile, EMPTY_PROFILE } from '../roleProfile';
import { RoleProfileEditor, RoleProfileView } from './RoleProfileSection';

/**
 * What the opening asks of a candidate, read out of the description by the
 * worker, and corrected here by the person who is actually hiring.
 *
 * **This is where a screening decision comes from.** T17 rejects candidates
 * against exactly this list, so it is shown before the CV upload rather than
 * under it: the order on the page is the order of the work.
 *
 * **Read as a job summary**: a few plain sections of bullets, the way an HR
 * would write the post. Required and preferred still never share a section,
 * because the difference decides whether missing something is a note or a
 * refusal, "Good to have" is the only one a miss cannot reject from.
 */

const KINDS: RequirementKind[] = ['SKILL', 'EXPERIENCE', 'LOCATION', 'CERTIFICATION'];

const KIND_LABEL: Record<RequirementKind, string> = {
  SKILL: 'Skill',
  EXPERIENCE: 'Experience',
  LOCATION: 'Location',
  CERTIFICATION: 'Certification',
};

const NECESSITIES: Necessity[] = ['REQUIRED', 'PREFERRED'];

const NECESSITY_LABEL: Record<Necessity, string> = {
  REQUIRED: 'Required',
  PREFERRED: 'Preferred',
};

/** One row being edited. The two text fields are kept as typed rather than as
 * numbers and arrays, so a half-written "1." or a trailing comma is not
 * rewritten under the cursor. */
interface Draft {
  key: number;
  kind: RequirementKind;
  label: string;
  necessity: Necessity;
  alternativesText: string;
  minimumYearsText: string;
}

let nextKey = 0;

function toDraft(requirement: Requirement): Draft {
  return {
    key: (nextKey += 1),
    kind: requirement.kind,
    label: requirement.label,
    necessity: requirement.necessity,
    alternativesText: requirement.alternatives.join(', '),
    minimumYearsText: requirement.minimumYears === null ? '' : String(requirement.minimumYears),
  };
}

function toRequirement(draft: Draft): Requirement {
  return {
    kind: draft.kind,
    label: draft.label.trim(),
    necessity: draft.necessity,
    alternatives: draft.alternativesText
      .split(',')
      .map((alternative) => alternative.trim())
      .filter(Boolean),
    // Only `EXPERIENCE` carries years, so a number left behind after changing
    // the kind is dropped rather than stored where nothing reads it.
    minimumYears:
      draft.kind === 'EXPERIENCE' && draft.minimumYearsText.trim() !== ''
        ? Number(draft.minimumYearsText)
        : null,
  };
}

/** What a row is wrong about, before the request is made. The server checks all
 * of this too; saying it here saves a round trip and points at the row. */
function rowProblem(draft: Draft): string | undefined {
  if (draft.label.trim() === '') return 'Give this requirement a name.';
  if (draft.kind !== 'EXPERIENCE' || draft.minimumYearsText.trim() === '') return undefined;
  const years = Number(draft.minimumYearsText);
  if (!Number.isFinite(years) || years < 0) return 'Years must be a number, and not negative.';
  return undefined;
}

/** A 422 names its fields as `requirements.0.label`; this is the row it means. */
function problemsByRow(error: ApiError): Record<number, string> {
  const byRow: Record<number, string> = {};
  for (const { field, message } of error.fieldErrors) {
    const [, index] = /^requirements\.(\d+)\./.exec(field) ?? [];
    if (index !== undefined) byRow[Number(index)] ??= message;
  }
  return byRow;
}

export function RequirementsCard({
  jobId,
  jobStatus,
  archived = false,
  className,
}: {
  jobId: string;
  jobStatus: JobStatus;
  /** Whether the opening has been put away, not a status, so not one of them. */
  archived?: boolean;
  className?: string;
}) {
  const { answer, status, error, retry, save, saving } = useRequirements(jobId);
  const [drafts, setDrafts] = useState<Draft[] | null>(null);
  const [problems, setProblems] = useState<Record<number, string>>({});
  const [saveError, setSaveError] = useState<ApiError | null>(null);
  const [profile, setProfile] = useState<RoleProfile>(EMPTY_PROFILE);

  // A closed opening is a record of what happened, and the API refuses to
  // rewrite what its candidates were judged against; an archived one is refused
  // for a reason the HR can undo. The sentence says which, and being able to
  // edit is the absence of one.
  // Published, they are fixed too (2026-10-02): every candidate is judged
  // against the same summary, so it is reviewed before publishing, not after.
  const frozen = archived
    ? 'This opening is archived, so they can no longer be changed.'
    : jobStatus === 'CLOSED'
      ? 'This opening is closed, so they can no longer be changed.'
      : jobStatus === 'OPEN' || jobStatus === 'HOLD'
        ? 'This opening is published, so they are fixed: every candidate is judged against the same ones. To change them, close it and create a new opening.'
        : null;
  const editable = frozen === null;

  const startEditing = () => {
    setDrafts((answer?.requirements ?? []).map(toDraft));
    setProfile(answer?.profile ?? EMPTY_PROFILE);
    setProblems({});
    setSaveError(null);
  };

  const handleSave = async () => {
    if (drafts === null) return;
    const found = Object.fromEntries(
      drafts.map((draft, index) => [index, rowProblem(draft)]).filter(([, problem]) => problem),
    ) as Record<number, string>;
    if (Object.keys(found).length > 0) {
      setProblems(found);
      return;
    }

    setProblems({});
    setSaveError(null);
    try {
      await save(drafts.map(toRequirement), cleanProfile(profile));
      setDrafts(null);
    } catch (cause) {
      const failure =
        cause instanceof ApiError
          ? cause
          : new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Something went wrong.' });
      setSaveError(failure);
      setProblems(problemsByRow(failure));
    }
  };

  return (
    <Card className={cn('mb-5', className)}>
      <CardHeader className="flex items-center justify-between gap-3">
        <span className="min-w-0">Job summary</span>
        {drafts === null && status === 'ready' && (
          <span className="flex items-center gap-1">
            <ReportButton topic="JOB_EXTRACTION" subjectId={jobId} />
            {editable && (
              <Button variant="ghost" size="sm" onClick={startEditing}>
                <Pencil size={12} strokeWidth={2} />
                {answer?.requirements.length ? 'Edit' : 'Write them'}
              </Button>
            )}
          </span>
        )}
      </CardHeader>

      <div className="px-5 py-5">
        {status === 'loading' && <Note>Loading requirements…</Note>}

        {status === 'error' && (
          <div className="flex flex-wrap items-center gap-3">
            <Note tone="warning">{error?.message ?? 'Could not load the requirements.'}</Note>
            <Button variant="ghost" size="sm" onClick={retry}>
              Try again
            </Button>
          </div>
        )}

        {status === 'ready' && answer !== null && drafts === null && (
          <>
            {/* Published, a note in place of the Edit button, so the HR
                knows it is fixed on purpose and what to do instead. */}
            {(jobStatus === 'OPEN' || jobStatus === 'HOLD') && !archived && (
              <p className="mb-4 text-[12px] leading-[1.6] text-ink-subtle">{frozen}</p>
            )}
            <Reading answer={answer} frozen={frozen} />
            <RoleProfileView profile={answer.profile} />
          </>
        )}

        {drafts !== null && (
          <Editor
            drafts={drafts}
            problems={problems}
            saving={saving}
            saveError={saveError}
            onChange={setDrafts}
            onCancel={() => setDrafts(null)}
            onSave={handleSave}
          >
            <RoleProfileEditor profile={profile} onChange={setProfile} />
          </Editor>
        )}
      </div>
    </Card>
  );
}

function Note({
  children,
  tone = 'muted',
}: {
  children: React.ReactNode;
  tone?: 'muted' | 'warning';
}) {
  return (
    <p className={cn('text-[13px]', tone === 'warning' ? 'text-review' : 'text-ink-muted')}>
      {children}
    </p>
  );
}

/** The three states a list can be in, and the list itself.
 *
 * They are three and not two on purpose: an empty list under `READY` is an
 * opening that asks for nothing in particular, under `PENDING` one nobody has
 * read yet, and under `FAILED` one nobody could. A screen that showed all
 * three as "no requirements" would be lying about two of them. */
function Reading({
  answer,
  frozen,
}: {
  answer: { status: string; requirements: Requirement[] };
  frozen: string | null;
}) {
  if (answer.status === 'PENDING') {
    return (
      <div className="flex items-center gap-2">
        <Loader size={14} strokeWidth={2} className="animate-spin text-ink-faint" />
        <Note>
          Reading the job description… this takes a few seconds, and the summary appears here when
          it is done.
        </Note>
      </div>
    );
  }

  if (answer.status === 'FAILED') {
    return (
      <div className="flex items-start gap-2">
        <TriangleAlert size={14} strokeWidth={2} className="mt-0.5 shrink-0 text-review" />
        <Note tone="warning">
          We could not read the requirements from this description.{' '}
          {frozen ?? 'Write them yourself, or edit the description to have another go.'}
        </Note>
      </div>
    );
  }

  if (answer.requirements.length === 0) {
    return <Note>This opening does not ask for anything in particular.</Note>;
  }

  // Sections an HR would write in a job post, not the screening engine's two
  // groups: what they must have, the experience asked for, where the job is,
  // and what would be nice. Bullets and nothing else, each requirement's kind
  // is what put it in its section, so it is not repeated on the line.
  const sections = SECTIONS.map(({ title, holds }) => ({
    title,
    items: answer.requirements.filter(holds),
  })).filter(({ items }) => items.length > 0);

  return (
    <div className="flex flex-col gap-6">
      {sections.map(({ title, items }) => (
        <section key={title} className="min-w-0">
          <h3 className="mb-2 text-[13px] font-semibold text-ink">{title}</h3>
          {/* Two columns once there is room: a dozen short bullets down one
              column is a long, thin list nobody reads top to bottom. */}
          <ul className="list-disc gap-x-10 pl-5 text-[13.5px] leading-[1.6] text-ink-body marker:text-ink-faint sm:columns-2">
            {items.map((item) => (
              <li key={`${item.kind}-${item.label}`} className="mb-1 break-inside-avoid">
                {bulletText(item)}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

const isRequired = (item: Requirement) => item.necessity === 'REQUIRED';

/** In reading order. Everything preferred is "Good to have", whatever its kind:
 * that it would only be nice is the thing worth knowing about it. */
const SECTIONS: { title: string; holds: (item: Requirement) => boolean }[] = [
  { title: 'Experience', holds: (item) => isRequired(item) && item.kind === 'EXPERIENCE' },
  {
    title: 'Must have',
    holds: (item) => isRequired(item) && (item.kind === 'SKILL' || item.kind === 'CERTIFICATION'),
  },
  { title: 'Location', holds: (item) => isRequired(item) && item.kind === 'LOCATION' },
  { title: 'Good to have', holds: (item) => !isRequired(item) },
];

/** The label, with the years when it does not already say them, they decide
 * the screening, and were once findable only by pressing Edit. */
function bulletText(item: Requirement): string {
  if (item.minimumYears === null || item.label.includes(String(item.minimumYears))) {
    return item.label;
  }
  return `${item.label} (${item.minimumYears}+ years)`;
}

function Editor({
  drafts,
  problems,
  saving,
  saveError,
  onChange,
  onCancel,
  onSave,
  children,
}: {
  /** More to correct in the same save: the role's profile. */
  children?: React.ReactNode;
  drafts: Draft[];
  problems: Record<number, string>;
  saving: boolean;
  saveError: ApiError | null;
  onChange: (drafts: Draft[]) => void;
  onCancel: () => void;
  onSave: () => void;
}) {
  const update = (index: number, change: Partial<Draft>) =>
    onChange(drafts.map((draft, at) => (at === index ? { ...draft, ...change } : draft)));

  return (
    <div>
      {drafts.length === 0 && (
        <Note>
          Nothing here yet. Add what a candidate must have for this opening. The screening runs on
          exactly this list.
        </Note>
      )}

      <ul className="flex flex-col gap-3">
        {drafts.map((draft, index) => (
          <li key={draft.key} className="border-b border-line pb-3 last:border-b-0 last:pb-0">
            <div className="flex flex-wrap items-start gap-2">
              <Select
                aria-label={`Kind of requirement ${index + 1}`}
                containerClassName="w-auto min-w-[9rem] flex-none"
                value={draft.kind}
                onChange={(event) => update(index, { kind: event.target.value as RequirementKind })}
              >
                {KINDS.map((kind) => (
                  <option key={kind} value={kind}>
                    {KIND_LABEL[kind]}
                  </option>
                ))}
              </Select>

              <Input
                aria-label={`Requirement ${index + 1}`}
                className="min-w-[12rem] flex-1"
                placeholder="Python, Pune, AWS Solutions Architect…"
                value={draft.label}
                onChange={(event) => update(index, { label: event.target.value })}
              />

              <Select
                aria-label={`Whether requirement ${index + 1} is required`}
                containerClassName="w-auto min-w-[9rem] flex-none"
                value={draft.necessity}
                onChange={(event) => update(index, { necessity: event.target.value as Necessity })}
              >
                {NECESSITIES.map((necessity) => (
                  <option key={necessity} value={necessity}>
                    {NECESSITY_LABEL[necessity]}
                  </option>
                ))}
              </Select>

              {draft.kind === 'EXPERIENCE' && (
                // Digits only, like the salary fields: `-3` and `abc` were
                // both accepted here and then refused by the server.
                <NumberField
                  aria-label={`Minimum years for requirement ${index + 1}`}
                  className="w-24 flex-none"
                  decimals={1}
                  max={MAX_REQUIREMENT_YEARS}
                  placeholder="Years"
                  value={draft.minimumYearsText}
                  onValueChange={(value) => update(index, { minimumYearsText: value })}
                />
              )}

              <Button
                variant="ghost"
                size="icon"
                aria-label={`Remove requirement ${index + 1}`}
                onClick={() => onChange(drafts.filter((_, at) => at !== index))}
              >
                <X size={14} strokeWidth={2} />
              </Button>
            </div>

            <Input
              aria-label={`Alternatives for requirement ${index + 1}`}
              className="mt-2"
              placeholder="Any one will do: FastAPI, Flask, Django"
              value={draft.alternativesText}
              onChange={(event) => update(index, { alternativesText: event.target.value })}
            />

            {problems[index] && (
              <p role="alert" className="mt-1 text-[12px] text-reject">
                {problems[index]}
              </p>
            )}
          </li>
        ))}
      </ul>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Button
          variant="ghost"
          size="sm"
          onClick={() =>
            onChange([
              ...drafts,
              {
                key: (nextKey += 1),
                kind: 'SKILL',
                label: '',
                necessity: 'REQUIRED',
                alternativesText: '',
                minimumYearsText: '',
              },
            ])
          }
        >
          <Plus size={12} strokeWidth={2} /> Add requirement
        </Button>
      </div>

      {children}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <div className="flex-1" />
        <Button variant="ghost" onClick={onCancel} disabled={saving}>
          Cancel
        </Button>
        <Button onClick={onSave} disabled={saving}>
          {saving ? 'Saving…' : 'Save'}
        </Button>
      </div>

      {saveError && (
        <p role="alert" className="mt-2 text-[12px] text-reject">
          {saveError.message}
          {saveError.traceId && (
            <span className="ml-1 text-ink-faint">
              Reference: <span className="font-mono">{saveError.traceId}</span>
            </span>
          )}
        </p>
      )}
    </div>
  );
}
