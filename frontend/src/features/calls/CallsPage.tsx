import { useMemo, useState } from 'react';
import { PageHeader } from '@/components/ui/PageHeader';
import { useJobs } from '@/features/jobs/useJobs';
import { cn } from '@/lib/cn';
import { calls, candidates } from '@/mocks';
import { CallDetailPanel } from './components/CallDetailPanel';
import { CallsTable } from './components/CallsTable';
import type { CallWithRelations } from './types';

export function CallsPage() {
  const { getJob } = useJobs();
  const [selectedCallId, setSelectedCallId] = useState<string | null>(null);

  const rows = useMemo<CallWithRelations[]>(
    () =>
      calls.map((call) => ({
        call,
        candidate: candidates.find((candidate) => candidate.id === call.candidateId),
        job: getJob(call.jobId),
      })),
    [getJob],
  );

  const selected = rows.find((row) => row.call.id === selectedCallId);
  const completedCount = calls.filter((call) => call.status === 'Completed').length;
  const scheduledCount = calls.filter((call) => call.status === 'Scheduled').length;

  const toggleSelected = (callId: string) =>
    setSelectedCallId((current) => (current === callId ? null : callId));

  return (
    <div className="p-8">
      <PageHeader
        title="Calls"
        subtitle={`${completedCount} completed · ${scheduledCount} scheduled`}
      />

      <div className={cn('grid gap-5', selected && 'grid-cols-[1fr_420px]')}>
        <CallsTable calls={rows} selectedCallId={selectedCallId} onSelect={toggleSelected} />
        {selected && <CallDetailPanel details={selected} onClose={() => setSelectedCallId(null)} />}
      </div>
    </div>
  );
}
