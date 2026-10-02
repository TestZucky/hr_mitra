import { Camera } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { ReportButton } from '@/features/feedback/ReportButton';
import { cn } from '@/lib/cn';
import { InterviewPhotos } from './InterviewPhotos';

/**
 * Who took the AI interview (2026-09-29): the camera photos from the call,
 * beside what the CV says, so the HR can compare the face with the person
 * they meet. A click opens one large. Every view is audit-logged by the API.
 */
export function InterviewPhotosCard({
  applicationId,
  count,
  className,
}: {
  applicationId: string;
  count: number;
  className?: string;
}) {
  return (
    <Card className={cn('p-4 sm:p-5', className)}>
      {/* Missing or wrong photos are reported on the interview (2026-10-02). */}
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-[13px] font-medium text-ink">
          <Camera size={14} strokeWidth={2} className="text-ink-muted" />
          Photos from the AI interview
        </h2>
        <ReportButton topic="INTERVIEW" subjectId={applicationId} className="-my-1" />
      </div>
      <InterviewPhotos
        applicationId={applicationId}
        count={count}
        label="from the AI interview"
        className="grid grid-cols-3 gap-2"
        thumbClassName="aspect-[4/3] w-full"
      />
    </Card>
  );
}
