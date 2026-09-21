import { Clock, X } from 'lucide-react';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { LabeledValue } from '@/components/ui/LabeledValue';
import { ScorePill } from '@/components/ui/ScorePill';
import { cn } from '@/lib/cn';
import { formatDateTime, formatDuration } from '@/lib/format';
import type { CallWithRelations } from '../types';

interface CallDetailPanelProps {
  details: CallWithRelations;
  onClose: () => void;
}

export function CallDetailPanel({
  details: { call, candidate, job },
  onClose,
}: CallDetailPanelProps) {
  return (
    <Card className="overflow-hidden max-lg:flex max-lg:h-full max-lg:flex-col max-lg:rounded-none max-lg:border-0">
      <div className="flex items-center justify-between border-b border-line px-5 py-4">
        <div>
          <h2 className="text-[13px] font-medium text-ink">{candidate?.name}</h2>
          <div className="text-[12px] text-ink-muted">{job?.title}</div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close call details"
          className="cursor-pointer text-ink-subtle transition-colors hover:text-ink-muted touch:-m-3.5 touch:p-3.5"
        >
          <X size={16} strokeWidth={1.75} />
        </button>
      </div>

      <div className="overflow-y-auto px-5 py-4 max-lg:min-h-0 max-lg:flex-1 lg:max-h-[calc(100vh-240px)]">
        <dl className="mb-5 flex flex-wrap gap-4">
          <LabeledValue label="Status" className="mt-1">
            <Badge status={call.status} />
          </LabeledValue>
          <LabeledValue label="Duration" className="mt-1">
            {formatDuration(call.durationSeconds)}
          </LabeledValue>
          <LabeledValue label="Score" className="mt-1">
            <ScorePill score={call.score} />
          </LabeledValue>
        </dl>

        {call.summary && (
          <section className="mb-5">
            <h3 className="mb-2 text-[12px] font-medium text-ink-muted">Summary</h3>
            <p className="rounded-sm bg-surface-muted px-3.5 py-3 text-[13px] leading-[1.7] text-ink-body">
              {call.summary}
            </p>
          </section>
        )}

        {call.transcript.length > 0 && (
          <section>
            <h3 className="mb-3 text-[12px] font-medium text-ink-muted">Transcript</h3>
            <div className="flex flex-col gap-3">
              {call.transcript.map((entry, index) => {
                const isAi = entry.speaker === 'AI';
                return (
                  <div key={index} className="flex items-start gap-2.5">
                    <div
                      className={cn(
                        'mt-0.5 shrink-0 rounded-[3px] px-1.5 py-0.5 text-[10px] font-semibold tracking-[0.3px]',
                        isAi ? 'bg-primary-tint text-primary' : 'bg-neutral-tint text-ink-muted',
                      )}
                    >
                      {isAi ? 'AI' : 'CAND'}
                    </div>
                    <p className="text-[13px] leading-[1.65] text-ink-body">{entry.text}</p>
                  </div>
                );
              })}
            </div>
          </section>
        )}

        {call.status === 'Scheduled' && (
          <div className="py-6 text-center text-ink-muted">
            <Clock size={24} strokeWidth={1.5} className="mx-auto mb-2 text-ink-faint" />
            <div className="text-[13px] font-medium">Call not yet started</div>
            <div className="mt-1 text-[12px] text-ink-subtle">
              Scheduled for {formatDateTime(call.scheduledAt)}
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}
