import { Pencil, PhoneCall, PhoneOff } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { ApiError } from '@/lib/api';
import type { Job } from '@/types';
import { changeAiCalls } from '../api';
import { aiCallsBody, type AiCallsValue } from '../aiCalls';
import { AiCallsField } from './AiCallsField';

/**
 * The opening's AI phone screen switch and call limit, beside the pass bar,
 * and the way to change them (2026-10-02).
 *
 * Editable after publishing, unlike the JD: it changes who gets a call, not
 * how anybody is judged. The dialog says so, since candidates before and
 * after the change are treated differently.
 */

interface AiCallsFilterProps {
  job: Job;
  /** How many this opening has used; null until the counts arrive. */
  used: number | null;
  /** Called with the saved opening. */
  onChanged: (job: Job) => void;
  /** Closed and archived openings keep theirs as it was. */
  editable: boolean;
}

export function AiCallsFilter({ job, used, onChanged, editable }: AiCallsFilterProps) {
  const [editing, setEditing] = useState(false);
  const Icon = job.aiCallsEnabled ? PhoneCall : PhoneOff;

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="inline-flex items-center gap-1.5 rounded-control border border-line bg-surface px-2.5 py-1 text-[12px] font-medium text-ink-muted tabular-nums">
        <Icon size={13} strokeWidth={2} aria-hidden />
        {summary(job, used)}
      </span>
      {editable && (
        <Button variant="quiet" size="sm" onClick={() => setEditing(true)}>
          <Pencil size={12} strokeWidth={2} aria-hidden /> Change
        </Button>
      )}
      {/* Mounted only while open, so it starts from the saved opening. */}
      {editing && (
        <ChangeAiCallsDialog
          job={job}
          onClose={() => setEditing(false)}
          onSaved={(saved) => {
            setEditing(false);
            onChanged(saved);
          }}
        />
      )}
    </div>
  );
}

/** "AI calls on · 3 of 20 used", in as many words as the opening has. */
function summary(job: Job, used: number | null): string {
  if (!job.aiCallsEnabled) return 'AI calls off';
  if (used === null) return 'AI calls on';
  return job.aiCallLimit === null
    ? `AI calls on · ${used} used`
    : `AI calls on · ${used} of ${job.aiCallLimit} used`;
}

function ChangeAiCallsDialog({
  job,
  onClose,
  onSaved,
}: {
  job: Job;
  onClose: () => void;
  onSaved: (job: Job) => void;
}) {
  const [value, setValue] = useState<AiCallsValue>({
    enabled: job.aiCallsEnabled,
    limit: job.aiCallLimit === null ? '' : String(job.aiCallLimit),
  });
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const body = aiCallsBody(value);
  const unchanged =
    body.aiCallsEnabled === job.aiCallsEnabled && body.aiCallLimit === job.aiCallLimit;

  const save = async () => {
    setBusy(true);
    setFailed(null);
    try {
      onSaved(await changeAiCalls(job.id, body));
    } catch (cause: unknown) {
      setFailed(cause instanceof ApiError ? cause.message : 'Could not change the AI calls.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      open
      onClose={onClose}
      aria-labelledby="ai-calls-title"
      className="inset-0 m-auto w-[min(92vw,560px)] flex-col rounded-lg border border-line p-0 shadow-lg open:flex"
    >
      <div className="border-b border-line px-6 py-4">
        <h2 id="ai-calls-title" className="text-[17px] font-semibold text-ink">
          AI phone screen for this opening
        </h2>
        <p className="mt-0.5 text-[13px] text-ink-muted">
          Applies from now on: candidates already called keep their call. Switching on, or raising
          the limit, sends a link to everyone waiting in the telephonic round without one.
        </p>
      </div>
      <div className="p-6">
        <AiCallsField value={value} onChange={setValue} />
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
        <Button onClick={() => void save()} disabled={busy || unchanged}>
          {busy ? 'Saving…' : 'Save'}
        </Button>
      </div>
    </Dialog>
  );
}
