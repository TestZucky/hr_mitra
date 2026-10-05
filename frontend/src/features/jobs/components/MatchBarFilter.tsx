import {
  ArrowDown,
  ArrowRight,
  MailCheck,
  Pencil,
  RefreshCw,
  Target,
  UserRound,
} from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/Button';
import { ConfirmDialog, type ConfirmPoint } from '@/components/ui/ConfirmDialog';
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
 * again. Save asks first (2026-10-05), saying what the move does to the
 * candidates already there, so the dialog itself only explains the bar.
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
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const lowering = value < job.minMatchPercent;

  const save = async () => {
    setBusy(true);
    setFailed(null);
    try {
      const saved = await changeMatchBar(job.id, value);
      setConfirming(false);
      onSaved(saved);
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
          they are rejected.
        </p>
      </div>
      <div className="p-6">
        <MatchBarField value={value} onChange={setValue} showEditableNote={false} />
      </div>
      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-6 py-4">
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button
          onClick={() => {
            setFailed(null);
            setConfirming(true);
          }}
          disabled={value === job.minMatchPercent}
        >
          Save
        </Button>
      </div>
      <ConfirmDialog
        open={confirming}
        title={`${lowering ? 'Lower' : 'Raise'} the bar from ${job.minMatchPercent}% to ${value}%?`}
        points={barPoints(lowering, job.aiCallsEnabled)}
        confirmLabel={busy ? 'Saving…' : lowering ? 'Lower the bar' : 'Raise the bar'}
        confirmVariant="primary"
        busy={busy}
        onConfirm={() => void save()}
        onCancel={() => setConfirming(false)}
      >
        {failed && (
          <p role="alert" className="text-[12px] text-reject">
            {failed}
          </p>
        )}
      </ConfirmDialog>
    </Dialog>
  );
}

/** What moving the bar does to the candidates already there (D23). */
function barPoints(lowering: boolean, aiCallsOn: boolean): ConfirmPoint[] {
  const relabel: ConfirmPoint = {
    icon: RefreshCw,
    text: 'Every candidate is re-labelled at once. Nobody is screened again.',
  };
  if (!lowering) {
    return [
      relabel,
      {
        icon: ArrowDown,
        text: 'Nobody moves back. Candidates already in the telephonic round stay there.',
      },
      { icon: MailCheck, text: 'Interview links already emailed stay valid.' },
    ];
  }
  return [
    relabel,
    {
      icon: ArrowRight,
      text: 'Everyone who now passes moves to the telephonic round, including candidates you rejected who have not had an AI call.',
    },
    aiCallsOn
      ? { icon: MailCheck, text: 'Each of them is emailed an AI phone screen link.' }
      : { icon: UserRound, text: 'AI calls are off, so they wait for you to call them.' },
  ];
}
