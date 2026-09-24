import { Pencil, Target } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import type { Job } from '@/types';
import { changeMatchBar } from '../api';
import { MatchBarField } from './MatchBarField';

/**
 * The opening's strictness bar, beside the list it filters (T39.3).
 *
 * **A toggle and a way to move the bar, nothing more.** Turning it on narrows
 * the list to candidates at or above the bar — never a REJECT (D17); moving
 * the bar changes which those are and screens nobody again, which is why it is
 * a small dialog and not a warning.
 *
 * The count is the opening's, from the stats, so it does not shrink as other
 * filters narrow the list beside it.
 */

interface MatchBarFilterProps {
  job: Job;
  /** `null` until the stats arrive: no number rather than a made-up 0. */
  meetingCount: number | null;
  active: boolean;
  onToggle: (active: boolean) => void;
  /** Called with the saved opening once the bar has moved. */
  onChanged: (job: Job) => void;
  /** Closed and archived openings keep their bar as it was. */
  editable: boolean;
}

export function MatchBarFilter({
  job,
  meetingCount,
  active,
  onToggle,
  onChanged,
  editable,
}: MatchBarFilterProps) {
  const [editing, setEditing] = useState(false);

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <button
        type="button"
        aria-pressed={active}
        onClick={() => onToggle(!active)}
        className={cn(
          'inline-flex cursor-pointer items-center gap-1.5 rounded-control border px-2.5 py-1 text-[12px] font-medium tabular-nums transition-colors',
          active
            ? 'border-primary-line bg-primary-tint text-primary'
            : 'border-line bg-surface text-ink-muted hover:border-line-strong hover:text-ink',
        )}
      >
        <Target size={13} strokeWidth={2} aria-hidden />
        {/* One run of text, so the count is part of the same sentence: a
            separate element lost the space before it, and the button was read
            out as "bar(7)". */}
        {`Meets your ${job.minMatchPercent}% bar${meetingCount === null ? '' : ` (${meetingCount})`}`}
      </button>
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
          Only changes which candidates count as meeting the bar. Nobody is screened again.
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
