import { Loader, Pencil, Plus, TriangleAlert, X } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Card, CardHeader } from '@/components/ui/Card';
import { Input, NumberField, Select } from '@/components/ui/FormControls';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import type { JobStatus, Necessity, Requirement, RequirementKind } from '@/types';
import { MAX_REQUIREMENT_YEARS } from '../constants';
import { useRequirements } from '../useRequirements';

/**
 * What the opening asks of a candidate — read out of the description by the
 * worker, and corrected here by the person who is actually hiring.
 *
 * **This is where a screening decision comes from.** T17 rejects candidates
 * against exactly this list, so it is shown before the CV upload rather than
 * under it: the order on the page is the order of the work.
 *
 * Required and preferred are separate groups, because the difference decides
 * whether missing something is a note or a refusal.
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
}: {
  jobId: string;
  jobStatus: JobStatus;
  /** Whether the opening has been put away — not a status, so not one of them. */
  archived?: boolean;
}) {
  const { answer, status, error, retry, save, saving } = useRequirements(jobId);
  const [drafts, setDrafts] = useState<Draft[] | null>(null);
  const [problems, setProblems] = useState<Record<number, string>>({});
  const [saveError, setSaveError] = useState<ApiError | null>(null);

  // A closed opening is a record of what happened, and the API refuses to
  // rewrite what its candidates were judged against; an archived one is refused
  // for a reason the HR can undo. The sentence says which, and being able to
  // edit is the absence of one.
  const frozen = archived
    ? 'This opening is archived, so they can no longer be changed.'
    : jobStatus === 'CLOSED'
      ? 'This opening is closed, so they can no longer be changed.'
      : null;
  const editable = frozen === null;

  const startEditing = () => {
    setDrafts((answer?.requirements ?? []).map(toDraft));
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
      await save(drafts.map(toRequirement));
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
    <Card className="mb-5">
      {/* "Requirements", not "What this opening asks for". A heading that is a
          whole clause reads as a caption somebody wrote in a hurry and wraps
          onto two lines next to its button; the sentence it was trying to say
          belongs under it, where it explains what the list is *for*. */}
      <CardHeader className="flex items-start justify-between gap-3">
        <span className="min-w-0">
          Requirements
          <span className="mt-1 block text-[13px] font-normal text-ink-muted">
            What a candidate is screened against.
          </span>
        </span>
        {drafts === null && status === 'ready' && editable && (
          <Button variant="ghost" size="sm" onClick={startEditing}>
            <Pencil size={12} strokeWidth={2} />
            {answer?.requirements.length ? 'Edit' : 'Write them'}
          </Button>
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
          <Reading answer={answer} frozen={frozen} />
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
          />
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
          Reading the job description… this takes a few seconds. Reload to see it, or write the
          requirements yourself.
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

  const required = answer.requirements.filter((item) => item.necessity === 'REQUIRED');
  const preferred = answer.requirements.filter((item) => item.necessity === 'PREFERRED');

  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:gap-8">
      <Group
        title="Required"
        subtitle="Missing one of these can reject a candidate."
        items={required}
      />
      <Group title="Preferred" subtitle="Only ever shown as missing." items={preferred} />
    </div>
  );
}

function Group({
  title,
  subtitle,
  items,
}: {
  title: string;
  subtitle: string;
  items: Requirement[];
}) {
  return (
    <section className="min-w-0 flex-1">
      <h3 className="text-[12px] font-medium tracking-[0.3px] text-ink-muted uppercase">{title}</h3>
      <p className="mt-0.5 text-[12px] text-ink-faint">{subtitle}</p>
      {items.length === 0 ? (
        <p className="mt-2 text-[13px] text-ink-faint">Nothing here.</p>
      ) : (
        <ul className="mt-2 flex flex-col gap-1.5">
          {items.map((item) => (
            <li key={`${item.kind}-${item.label}`} className="text-[13px] text-ink">
              <span className="mr-2 rounded-sm bg-neutral-tint px-1.5 py-0.5 text-[11px] text-ink-muted">
                {KIND_LABEL[item.kind]}
              </span>
              {item.label}
              {item.alternatives.length > 0 && (
                <span className="block text-[12px] text-ink-faint">
                  Any one of: {item.alternatives.join(', ')}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Editor({
  drafts,
  problems,
  saving,
  saveError,
  onChange,
  onCancel,
  onSave,
}: {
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
          Nothing here yet. Add what a candidate must have for this opening — the screening runs on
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
              placeholder="Any one will do — FastAPI, Flask, Django"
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
        <div className="flex-1" />
        <Button variant="ghost" onClick={onCancel} disabled={saving}>
          Cancel
        </Button>
        <Button onClick={onSave} disabled={saving}>
          {saving ? 'Saving…' : 'Save requirements'}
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
