import { Check, CircleAlert, Loader, Upload, X } from 'lucide-react';
import { useRef, useState, type DragEvent } from 'react';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';
import type { JobStatus } from '@/types';
import { MAX_CV_FILES } from '../constants';
import { useCvUpload, type CvState, type PickedCv } from '../useCvUpload';

/**
 * Bulk CV upload — the main action of the product.
 *
 * The HR drops a folder on the opening and walks away, so the screen's job is
 * to be specific about what happened to each file. One file in a hundred being
 * a screenshot is not a failed upload, and nobody is going to re-pick the other
 * ninety-nine to fix it: every file gets a row, and a row that was refused says
 * why, in words the server wrote for a person to read.
 *
 * **A rejected file is removed, not retried.** The server judged it — not a
 * PDF, a duplicate, too large — so sending it again is the same answer. A file
 * the request never came back about is different, and the upload button sends
 * exactly those: what has not landed, never the whole batch again.
 */

const STATE_LABEL: Record<CvState, string> = {
  waiting: 'Ready to send',
  uploading: 'Uploading…',
  added: 'Added — queued for screening',
  rejected: 'Not added',
  failed: 'Not sent',
};

function megabytes(bytes: number): string {
  const mb = bytes / (1024 * 1024);
  return mb < 0.1 ? '<0.1 MB' : `${mb.toFixed(1)} MB`;
}

interface CvUploadCardProps {
  jobId: string;
  jobStatus: JobStatus;
  /** Called once a batch has landed, so the list below shows the new rows as
   * the card says they were added rather than on its next poll. */
  onUploaded?: () => void;
}

export function CvUploadCard({ jobId, jobStatus, onUploaded }: CvUploadCardProps) {
  const {
    files,
    pendingCount,
    addedCount,
    uploading,
    batchProblem,
    error,
    add,
    remove,
    send,
    reset,
  } = useCvUpload(jobId);
  const [dragging, setDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // A closed opening is a record of what happened; the API refuses CVs for one
  // with a 409. Nothing to offer here rather than a button that cannot work.
  const open = jobStatus !== 'CLOSED';

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    if (!open) return;
    add([...event.dataTransfer.files]);
  };

  if (!open) {
    return (
      <Card className="mb-5 px-5 py-4 max-sm:px-4">
        <div className="text-[13px] font-medium text-ink">Bulk CV upload</div>
        <p className="mt-0.5 text-[12px] text-ink-muted">
          This opening is closed, so it takes no more CVs.
        </p>
      </Card>
    );
  }

  return (
    <Card
      className={cn(
        'mb-5 border-dashed border-line-strong',
        dragging && 'border-primary bg-primary-tint',
      )}
      onDragOver={(event) => {
        // Without this the browser opens the file instead of letting the page
        // have it, and no drop event is ever fired.
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
    >
      <div className="flex gap-4 px-5 py-4 max-sm:flex-col max-sm:px-4 sm:items-center">
        <div className="flex-1">
          <div className="text-[13px] font-medium text-ink">Bulk CV upload</div>
          <p className="mt-0.5 text-[12px] text-ink-muted">
            Drop CVs here, or choose them. PDF or Word, up to {MAX_CV_FILES} at a time.
          </p>
        </div>

        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept=".pdf,.docx"
          className="hidden"
          aria-label="Choose CVs"
          onChange={(event) => {
            add([...(event.target.files ?? [])]);
            // Cleared so picking the same file again still fires a change — the
            // usual way a re-pick after a removal silently does nothing.
            event.target.value = '';
          }}
        />

        <div className="flex gap-2 max-sm:flex-col">
          <Button
            variant={files.length === 0 ? 'primary' : 'ghost'}
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            className="max-sm:justify-center"
          >
            <Upload size={14} strokeWidth={2} /> Choose CVs
          </Button>
          {/* Only while there is something to send. A batch that has all landed
              leaves nothing pending, and a full-strength "Upload 0 CVs" that
              cannot be pressed is a button offering work that is already done. */}
          {pendingCount > 0 && (
            <Button
              onClick={async () => {
                await send();
                // Whatever happened: a batch where one file was a duplicate
                // still added the rest, and there is no outcome where asking
                // the list again is wrong.
                onUploaded?.();
              }}
              disabled={uploading || batchProblem !== null}
              className="max-sm:justify-center"
            >
              {uploading ? (
                <>
                  <Loader size={14} strokeWidth={2} className="animate-spin" /> Uploading…
                </>
              ) : (
                `Upload ${pendingCount} ${pendingCount === 1 ? 'CV' : 'CVs'}`
              )}
            </Button>
          )}
        </div>
      </div>

      {(batchProblem !== null || error !== null) && (
        <div className="border-t border-line px-5 py-3 max-sm:px-4">
          <p className="flex items-start gap-2 text-[13px] text-review">
            <CircleAlert size={14} strokeWidth={2} className="mt-0.5 shrink-0" />
            {/* The server's own wording. A 403 over the free allowance says how
                many are left, which is more useful than anything this screen
                could invent. */}
            <span>{batchProblem ?? error?.message}</span>
          </p>
          {error?.traceId && (
            <p className="mt-1 pl-6 text-[11px] text-ink-faint">
              Reference: <span className="font-mono">{error.traceId}</span>
            </p>
          )}
        </div>
      )}

      {files.length > 0 && (
        <>
          <ul className="max-h-72 divide-y divide-line overflow-y-auto border-t border-line">
            {files.map((cv) => (
              <FileRow key={cv.key} cv={cv} onRemove={() => remove(cv.key)} busy={uploading} />
            ))}
          </ul>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-5 py-3 max-sm:px-4">
            <p className="text-[12px] text-ink-muted" role="status">
              {addedCount > 0
                ? `${addedCount} of ${files.length} added — results appear below as screening completes.`
                : `${files.length} ${files.length === 1 ? 'file' : 'files'} chosen.`}
            </p>
            <Button variant="ghost" size="sm" onClick={reset} disabled={uploading}>
              Clear list
            </Button>
          </div>
        </>
      )}
    </Card>
  );
}

function FileRow({ cv, onRemove, busy }: { cv: PickedCv; onRemove: () => void; busy: boolean }) {
  return (
    <li className="flex items-start gap-3 px-5 py-2.5 max-sm:px-4">
      <StateIcon state={cv.state} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          {/* `break-all`: a CV is often named after the candidate and can run
              long, and a name that overflows pushes the remove button off a
              phone screen. */}
          <span className="text-[13px] break-all text-ink">{cv.name}</span>
          <span className="text-[11px] text-ink-faint">{megabytes(cv.size)}</span>
        </div>
        <p
          className={cn(
            'text-[12px]',
            cv.state === 'added' ? 'text-primary' : cv.problem ? 'text-review' : 'text-ink-muted',
          )}
        >
          {cv.problem ?? STATE_LABEL[cv.state]}
        </p>
      </div>
      {/* Removing an added row would only hide it — the CV is already being
          screened, and the list below is where it lives now. */}
      {cv.state !== 'added' && (
        <button
          type="button"
          onClick={onRemove}
          disabled={busy}
          aria-label={`Remove ${cv.name}`}
          className="mt-0.5 rounded-sm p-0.5 text-ink-faint hover:text-ink disabled:opacity-40"
        >
          <X size={14} strokeWidth={2} />
        </button>
      )}
    </li>
  );
}

function StateIcon({ state }: { state: CvState }) {
  if (state === 'uploading') {
    return (
      <Loader size={14} strokeWidth={2} className="mt-1 shrink-0 animate-spin text-ink-faint" />
    );
  }
  if (state === 'added') {
    return <Check size={14} strokeWidth={2} className="mt-1 shrink-0 text-primary" />;
  }
  if (state === 'rejected' || state === 'failed') {
    return <CircleAlert size={14} strokeWidth={2} className="mt-1 shrink-0 text-review" />;
  }
  return <Upload size={14} strokeWidth={2} className="mt-1 shrink-0 text-ink-faint" />;
}
