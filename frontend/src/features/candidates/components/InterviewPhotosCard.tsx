import { Camera } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import { interviewPhotoUrl } from '../api';

/**
 * Who took the AI interview (2026-09-29): the camera photos from the call,
 * beside what the CV says, so the HR can compare the face with the person
 * they meet. Every view is audit-logged by the API.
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
      <h2 className="mb-3 flex items-center gap-2 text-[13px] font-medium text-ink">
        <Camera size={14} strokeWidth={2} className="text-ink-muted" />
        Photos from the AI interview
      </h2>
      <div className="grid grid-cols-3 gap-2">
        {Array.from({ length: count }, (_, index) => (
          <img
            key={index}
            src={interviewPhotoUrl(applicationId, index)}
            alt={`Photo ${index + 1} from the AI interview`}
            loading="lazy"
            className="aspect-[4/3] w-full rounded-md border border-line object-cover"
          />
        ))}
      </div>
    </Card>
  );
}
