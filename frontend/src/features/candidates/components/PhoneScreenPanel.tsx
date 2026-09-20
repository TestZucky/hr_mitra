import { Check, Mic } from 'lucide-react';
import { useState } from 'react';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { ScorePill } from '@/components/ui/ScorePill';
import type { Call } from '@/types';

/** Shows the candidate's AI phone screen, or lets HR schedule one. */
export function PhoneScreenPanel({ call }: { call: Call | undefined }) {
  const [isScheduled, setIsScheduled] = useState(false);

  return (
    <Card className="mb-4 p-5">
      <h2 className="mb-1 text-[13px] font-medium text-ink">AI Phone Screen</h2>
      <p className="mb-3.5 text-[12px] text-ink-muted">
        Schedule an automated phone screen for this candidate. The AI will ask role-specific
        questions and generate a detailed report.
      </p>

      {call ? (
        <>
          <div className="mb-2.5 flex items-center gap-2">
            <Badge status={call.status} />
            {call.score !== null && (
              <span className="text-[13px] text-ink-muted">
                Score: <ScorePill score={call.score} />
              </span>
            )}
          </div>
          {call.status === 'Completed' && (
            <p className="rounded-sm bg-surface-muted px-3 py-2.5 text-[12px] leading-[1.6] text-ink-body">
              {call.summary}
            </p>
          )}
        </>
      ) : (
        <Button
          fullWidth
          variant={isScheduled ? 'success' : 'primary'}
          onClick={() => setIsScheduled(true)}
        >
          {isScheduled ? (
            <>
              <Check size={14} strokeWidth={2} /> Call Scheduled
            </>
          ) : (
            <>
              <Mic size={14} strokeWidth={2} /> Start AI Call
            </>
          )}
        </Button>
      )}
    </Card>
  );
}
