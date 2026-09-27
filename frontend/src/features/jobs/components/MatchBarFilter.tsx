import { Pencil, Target } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { ApiError } from '@/lib/api';
import type { Job } from '@/types';
import { changeMatchBar } from '../api';
import { MatchBarField } from './MatchBarField';

/** How far under the bar is still a person's to decide (D23), the backend's
 * `REVIEW_BAND`, which decides; this only says so. */
export const REVIEW_BAND = 5;

/**
 * The opening's pass bar, beside the tabs it decides (D23), and the way to
 * move it.
 *
 * **Not a filter any more**: at or above the bar is PASS, up to five points
 * under it REVIEW, further under REJECT, so the PASS tab is what "meets the
 * bar" used to be. Moving it re-labels candidates at once and screens nobody
 * again, which is why it is a small dialog and not a warning.
 */

interface MatchBarFilterProps {
  job: Job;
  /** Called with the saved opening once the bar has moved. */
  onChanged: (job: Job) => void;
  /** Closed and archived openings keep their bar as it was. */
  editable: boolean;
}

export function MatchBarFilter({ job, onChanged, editable }: MatchBarFilterProps) {
  const [editing, setEditing] = useState(false);

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span
        title={`PASS at ${job.minMatchPercent}% or more · REVIEW from ${Math.max(job.minMatchPercent - REVIEW_BAND, 0)}% · REJECT below that`}
        className="inline-flex items-center gap-1.5 rounded-control border border-line bg-surface px-2.5 py-1 text-[12px] font-medium text-ink-muted tabular-nums"
      >
        <Target size={13} strokeWidth={2} aria-hidden />
        Pass bar {job.minMatchPercent}%
      </span>
      {editable && (
        <Button variant="quiet" size="sm" onClick={() => setEditing(true)}>
          <Pencil size={12} strokeWidth={2} aria-hidden /> Change bar
        </Button>
      )}
      <ChangeBarDialog
        job={job}
        open={editing}
        onClose={() => setEditing(false)}
        onSaved={(saved) => {
          setEditing(false);
          onChanged(saved);
        }}
      />
    </div>
  );
}

function ChangeBarDialog({
  job,
  open,
  onClose,
  onSaved,
}: {
  job: Job;
  open: boolean;
  onClose: () => void;
  onSaved: (job: Job) => void;
}) {
  const [value, setValue] = useState(job.minMatchPercent);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  const save = async () => {
    setBusy(true);
    setFailed(null);
    try {
      onSaved(await changeMatchBar(job.id, value));
    } catch (cause: unknown) {
      setFailed(cause instanceof ApiError ? cause.message : 'Could not change the bar.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      aria-labelledby="match-bar-title"
      className="inset-0 m-auto w-[min(92vw,480px)] flex-col rounded-lg border border-line p-0 shadow-lg open:flex"
    >
      <div className="border-b border-line px-6 py-4">
        <h2 id="match-bar-title" className="text-[17px] font-semibold text-ink">
          How closely should candidates match?
        </h2>
        <p className="mt-0.5 text-[13px] text-ink-muted">
          At or above it they pass; up to {REVIEW_BAND} points under, you decide; further under,
          they are rejected. Every candidate is re-labelled at once, and nobody is screened again.
          Lowering it moves everyone who now passes on to the telephonic round, including candidates
          you rejected who have not had an AI call.
        </p>
      </div>
      <div className="p-6">
        <MatchBarField value={value} onChange={setValue} showEditableNote={false} />
      </div>
      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-6 py-4">
        {failed && (
          <p role="alert" className="mr-auto text-[12px] text-reject">
            {failed}
          </p>
        )}
        <Button variant="ghost" onClick={onClose} disabled={busy}>
          Cancel
        </Button>
        <Button onClick={() => void save()} disabled={busy || value === job.minMatchPercent}>
          {busy ? 'Saving…' : 'Save'}
        </Button>
      </div>
    </Dialog>
  );
}
