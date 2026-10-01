import { ChevronLeft, ChevronRight, X } from 'lucide-react';
import { useState, type KeyboardEvent } from 'react';
import { Dialog } from '@/components/ui/Dialog';
import { cn } from '@/lib/cn';
import { interviewPhotoUrl } from '../api';

/**
 * The camera photos from an AI interview, each a button that opens it large,
 * so the HR can study the face before they meet the person. Arrows (on screen
 * or on the keyboard) step through the others without closing.
 */
export function InterviewPhotos({
  applicationId,
  count,
  label,
  className,
  thumbClassName,
}: {
  applicationId: string;
  count: number;
  /** Names each photo: "Photo 2 from the call". */
  label: string;
  className?: string;
  thumbClassName?: string;
}) {
  const [open, setOpen] = useState<number | null>(null);
  const name = (index: number) => `Photo ${index + 1} ${label}`;
  const step = (by: number) =>
    setOpen((index) => (index === null ? null : (index + by + count) % count));

  const onKeyDown = (event: KeyboardEvent<HTMLDialogElement>) => {
    if (count < 2) return;
    if (event.key === 'ArrowLeft') step(-1);
    if (event.key === 'ArrowRight') step(1);
  };

  return (
    <>
      <div className={className}>
        {Array.from({ length: count }, (_, index) => (
          <button
            key={index}
            type="button"
            onClick={() => setOpen(index)}
            aria-label={`Enlarge ${name(index).toLowerCase()}`}
            className="cursor-zoom-in rounded-md focus-visible:ring-2 focus-visible:ring-primary focus-visible:outline-none"
          >
            <img
              src={interviewPhotoUrl(applicationId, index)}
              alt={name(index)}
              loading="lazy"
              className={cn('rounded-md border border-line object-cover', thumbClassName)}
            />
          </button>
        ))}
      </div>

      <Dialog
        open={open !== null}
        onClose={() => setOpen(null)}
        onKeyDown={onKeyDown}
        aria-label={open === null ? undefined : name(open)}
        className="top-1/2 left-1/2 w-[min(880px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 overflow-hidden rounded-lg border border-line/70 bg-surface p-0 shadow-lg"
      >
        {open !== null && (
          <div className="relative">
            <img
              src={interviewPhotoUrl(applicationId, open)}
              alt={name(open)}
              className="max-h-[80vh] w-full bg-ink object-contain"
            />
            <button
              type="button"
              onClick={() => setOpen(null)}
              aria-label="Close"
              className="absolute top-2 right-2 rounded-full bg-surface/90 p-1.5 text-ink shadow-sm hover:bg-surface"
            >
              <X size={16} strokeWidth={2} />
            </button>
            {count > 1 && (
              <>
                <button
                  type="button"
                  onClick={() => step(-1)}
                  aria-label="Previous photo"
                  className="absolute top-1/2 left-2 -translate-y-1/2 rounded-full bg-surface/90 p-1.5 text-ink shadow-sm hover:bg-surface"
                >
                  <ChevronLeft size={18} strokeWidth={2} />
                </button>
                <button
                  type="button"
                  onClick={() => step(1)}
                  aria-label="Next photo"
                  className="absolute top-1/2 right-2 -translate-y-1/2 rounded-full bg-surface/90 p-1.5 text-ink shadow-sm hover:bg-surface"
                >
                  <ChevronRight size={18} strokeWidth={2} />
                </button>
                <p className="absolute bottom-2 left-1/2 -translate-x-1/2 rounded-full bg-surface/90 px-2.5 py-0.5 text-[12px] text-ink">
                  {open + 1} of {count}
                </p>
              </>
            )}
          </div>
        )}
      </Dialog>
    </>
  );
}
