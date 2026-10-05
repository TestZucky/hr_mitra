import { MailCheck, PhoneCall, PhoneOff, Power, Send, UserRound } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/Button';
import { ConfirmDialog, type ConfirmPoint } from '@/components/ui/ConfirmDialog';
import { ApiError } from '@/lib/api';
import type { Job } from '@/types';
import { changeAiCalls } from '../api';

/**
 * The opening's AI phone screen switch, beside the pass bar, and the way to
 * flip it (2026-10-02).
 *
 * Editable after publishing, unlike the JD: it changes who gets a call, not
 * how anybody is judged. Flipping it asks first (2026-10-05), because
 * candidates before and after are treated differently, and the HR should know
 * that **links already emailed stay valid** either way. The per-opening call
 * limit that lived here was taken out the same day.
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

const KEPT_LINKS: ConfirmPoint = {
  icon: MailCheck,
  text: 'Links already emailed stay valid. Those candidates can still take their call.',
};

const TURN_OFF_POINTS: ConfirmPoint[] = [
  {
    icon: PhoneOff,
    text: 'Candidates who pass the CV screen from now on get no AI call.',
  },
  {
    icon: UserRound,
    text: 'They wait in the telephonic round for you to call them or send a link.',
  },
  KEPT_LINKS,
];

const TURN_ON_POINTS: ConfirmPoint[] = [
  {
    icon: Send,
    text: 'Everyone waiting in the telephonic round without a link is emailed one now.',
  },
  {
    icon: PhoneCall,
    text: 'Candidates who pass the CV screen from now on get a link on their own.',
  },
  KEPT_LINKS,
];

export function AiCallsFilter({ job, used, onChanged, editable }: AiCallsFilterProps) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const on = job.aiCallsEnabled;
  const Icon = on ? PhoneCall : PhoneOff;

  const flip = async () => {
    setBusy(true);
    setFailed(null);
    try {
      onChanged(await changeAiCalls(job.id, !on));
      setAsking(false);
    } catch (cause: unknown) {
      setFailed(cause instanceof ApiError ? cause.message : 'Could not change the AI calls.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="inline-flex items-center gap-1.5 rounded-control border border-line bg-surface px-2.5 py-1 text-[12px] font-medium text-ink-muted tabular-nums">
        <Icon size={13} strokeWidth={2} aria-hidden />
        {summary(on, used)}
      </span>
      {editable && (
        <Button
          variant="quiet"
          size="sm"
          onClick={() => {
            setFailed(null);
            setAsking(true);
          }}
        >
          <Power size={12} strokeWidth={2} aria-hidden /> {on ? 'Turn off' : 'Turn on'}
        </Button>
      )}
      <ConfirmDialog
        open={asking}
        title={on ? 'Turn off AI calls for this opening?' : 'Turn on AI calls for this opening?'}
        points={on ? TURN_OFF_POINTS : TURN_ON_POINTS}
        confirmLabel={busy ? 'Saving…' : on ? 'Turn off' : 'Turn on'}
        confirmVariant="primary"
        busy={busy}
        onConfirm={() => void flip()}
        onCancel={() => setAsking(false)}
      >
        {failed && (
          <p role="alert" className="text-[12px] text-reject">
            {failed}
          </p>
        )}
      </ConfirmDialog>
    </div>
  );
}

/** "AI calls on · 3 used", in as many words as the counts allow. */
function summary(on: boolean, used: number | null): string {
  if (!on) return 'AI calls off';
  return used === null ? 'AI calls on' : `AI calls on · ${used} used`;
}
