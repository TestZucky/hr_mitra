import { Check, CircleAlert, FileText, Loader, Trash2, Upload, X } from 'lucide-react';
import { useRef, useState, type DragEvent, type ReactNode } from 'react';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { PaidPlanLink } from '@/features/plan/PaidPlanLink';
import { leftOf, runningLow, useFreePlan, usedUp } from '@/features/plan/useFreePlan';
import { cn } from '@/lib/cn';
import type { Allowance, JobStatus } from '@/types';
import { MAX_CV_FILES } from '../constants';
import { filesFromDrop } from '../filesFromDrop';
import { useCvUpload, type CvState, type PickedCv } from '../useCvUpload';
import { useUploadProgress } from '../useUploadProgress';

/**
 * Bulk CV upload, the main action of the product.
 *
 * **It is a picker, and one file is as normal as a hundred.** What was here
 * before read as a settings row with a button on the right: a line of text, a
 * "Choose CVs" button, and a drop target you could only find out about by
 * reading the sentence. The thing an HR does most often in this product should
 * be the largest thing on the screen and should look like somewhere to put
 * files, so it is a drop zone with the button inside it, and it says what it
 * takes rather than making you try.
 *
 * The HR drops a folder on the opening and walks away, so the rest of the
 * screen's job is to be specific about what happened to each file. One file in
 * a hundred being a screenshot is not a failed upload, and nobody is going to
 * re-pick the other ninety-nine to fix it: every file gets a row, and a row
 * that was refused says why, in words the server wrote for a person to read.
 *
 * **A rejected file is removed, not retried.** The server judged it, not a
 * PDF, a duplicate, too large, so sending it again is the same answer. A file
 * the request never came back about is different, and the upload button sends
 * exactly those: what has not landed, never the whole batch again.
 *
 * **A folder really is a folder.** The copy has promised one since this panel
 * was built, and dropping one put a single row on screen called "Resumes",
 * `dataTransfer.files` holds the folder, never what is inside it. `filesFromDrop`
 * walks in.
 *
 * **There is no folder button.** A folder picker (`webkitdirectory`) makes
 * Chrome ask "Upload N files to this site? Only do this if you trust the
 * site", which no page can turn off and which reads as a warning about this
 * one. Dragging a folder asks nothing, and so does the file picker, where
 * select-all takes every CV in a folder, so the card offers those two and
 * says how.
 */

// Select-all in the file dialog, as the HR's own keyboard spells it.
const SELECT_ALL =
  typeof navigator !== 'undefined' && /Mac/.test(navigator.userAgent) ? '⌘A' : 'Ctrl+A';

const STATE_LABEL: Record<CvState, string> = {
  waiting: 'Ready to send',
  uploading: 'Uploading…',
  added: 'Added, queued for screening',
  rejected: 'Not added',
  failed: 'Not sent',
};

/** The free plan's CVs, so a batch too big for what is left is known before
 * it is picked, not only when the upload is refused. */
function FreeCvsLeft({ cvs }: { cvs: Allowance }) {
  if (usedUp(cvs)) {
    return (
      <p className="mt-3 text-[12px] text-review max-sm:w-full">
        All {cvs.allowance} free CVs are used. <PaidPlanLink />.
      </p>
    );
  }
  return (
    <p
      className={cn(
        'mt-3 text-[12px] max-sm:w-full',
        runningLow(cvs) ? 'text-review' : 'text-ink-subtle',
      )}
    >
      {leftOf(cvs)} of {cvs.allowance} free CVs left
    </p>
  );
}

/** The free plan's AI phone screens, beside the CVs (2026-10-01): a CV that
 * passes the bar is sent a call with nobody clicking, so this is where what
 * is left is worth seeing, not only on a candidate's page. */
function FreeCallsLeft({ calls }: { calls: Allowance }) {
  if (usedUp(calls)) {
    return (
      <p className="text-[12px] text-review max-sm:w-full">
        All {calls.allowance} free AI phone screens are used, so candidates who pass will need a
        call from you. <PaidPlanLink />.
      </p>
    );
  }
  return (
    <p
      className={cn(
        'text-[12px] max-sm:w-full',
        runningLow(calls) ? 'text-review' : 'text-ink-subtle',
      )}
    >
      {leftOf(calls)} of {calls.allowance} free AI phone screens left
    </p>
  );
}

function megabytes(bytes: number): string {
  const mb = bytes / (1024 * 1024);
  return mb < 0.1 ? '<0.1 MB' : `${mb.toFixed(1)} MB`;
}

interface CvUploadCardProps {
  /** `null` on the jobs list: the CVs go to no opening, and the server matches
   * each one to the opening it fits best (T35.1). */
  jobId: string | null;
  /** Left out with no opening, where there is no status to be shut by. */
  jobStatus?: JobStatus;
  /** Whether the opening has been put away. Its own prop rather than a fourth
   * status, because archiving is not one: a draft, an open and a closed
   * opening can each be archived. */
  archived?: boolean;
  /** Called once a batch has landed, so the list below shows the new rows as
   * the card says they were added rather than on its next poll. */
  onUploaded?: () => void;
  /** Why nothing can be uploaded yet. The card is shown as it will be, dimmed,
   * its buttons disabled and drops ignored, and says this on hover, rather
   * than being replaced by a different card that has to be learned twice. */
  unavailable?: string;
  /** Rendered inside the card, above the drop zone. Nothing uses it today; it
   * is the seam for anything that has to be said before the files matter. */
  above?: ReactNode;
  className?: string;
}

export function CvUploadCard({
  jobId,
  jobStatus,
  archived = false,
  onUploaded,
  above,
  unavailable,
  className,
}: CvUploadCardProps) {
  const {
    files,
    pendingCount,
    addedIds,
    uploading,
    batchProblem,
    error,
    add,
    remove,
    send,
    reset,
    clearAdded,
  } = useCvUpload(jobId);
  const progress = useUploadProgress(addedIds);
  // An added CV is summed up by the progress line rather than kept as a row:
  // the rows left are the ones still to send, or to fix.
  const rows = files.filter((cv) => cv.state !== 'added');
  const { freePlan, refresh: refreshFreePlan } = useFreePlan();
  const [dragging, setDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // The API refuses CVs for each of these with a 409, so there is nothing to offer
  // here rather than a button that cannot work. Said in the words of whichever
  // one it is: an HR told "closed" about an opening they archived a minute ago
  // goes looking for the wrong thing.
  // Only an opening that is actively recruiting takes CVs.
  const shut = archived
    ? 'This opening is archived. Restore it to send more CVs.'
    : jobStatus === 'CLOSED'
      ? 'This opening is closed, so it takes no more CVs.'
      : jobStatus === 'DRAFT'
        ? 'Publish this opening to start sending CVs to it.'
        : jobStatus === 'HOLD'
          ? 'This opening is paused. Resume it to send more CVs.'
          : null;

  if (shut) {
    return (
      <Card className={cn('mb-5 px-5 py-4', className)}>
        <div className="text-[14px] font-semibold text-ink">Candidate CVs</div>
        <p className="mt-1 text-[13px] text-ink-muted">{shut}</p>
      </Card>
    );
  }

  return (
    <Card className={cn('mb-5 overflow-hidden', className)}>
      {above}
      <div
        aria-disabled={unavailable ? true : undefined}
        onDragOver={(event: DragEvent) => {
          // Without this the browser opens the file instead of letting the page
          // have it, and no drop event is ever fired, which is also why an
          // unavailable card still takes the event, and then does nothing.
          event.preventDefault();
          if (!unavailable) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event: DragEvent) => {
          event.preventDefault();
          setDragging(false);
          if (unavailable) return;
          // `filesFromDrop` reads the transfer synchronously and resolves
          // later, which it has to: a `DataTransfer` is emptied the moment
          // this handler returns.
          void filesFromDrop(event.dataTransfer).then(add);
        }}
        className={cn(
          'group relative m-3 rounded-control border border-dashed px-6 py-9 text-center transition-colors',
          // A phone has nothing to drag, so the zone is one row: icon, title
          // and the button, rather than a box a third of the screen tall.
          'max-sm:flex max-sm:flex-wrap max-sm:items-center max-sm:gap-3 max-sm:px-4 max-sm:py-4 max-sm:text-left',
          unavailable
            ? 'cursor-not-allowed border-line-strong bg-surface-muted'
            : dragging
              ? 'border-primary bg-primary-tint'
              : 'border-line-strong bg-surface-muted hover:border-primary-line',
        )}
      >
        {/* Drawn by the page, not the browser's `title`: a disabled button
            fires no mouse events, so a native tooltip on it never appears.
            Hovering anywhere on the zone shows it; a screen reader gets it
            from the buttons' description instead. */}
        {unavailable && (
          <span
            id="cv-upload-unavailable"
            role="tooltip"
            className="pointer-events-none absolute top-3 left-1/2 z-10 -translate-x-1/2 rounded-control bg-ink px-2.5 py-1.5 text-[12px] font-medium whitespace-nowrap text-canvas opacity-0 shadow-md transition-opacity group-hover:opacity-100"
          >
            {unavailable}
          </span>
        )}
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept=".pdf,.docx"
          className="sr-only"
          aria-label="Choose CVs"
          disabled={unavailable !== undefined}
          onChange={(event) => {
            add([...(event.target.files ?? [])]);
            // Cleared so picking the same file again still fires a change, the
            // usual way a re-pick after a removal silently does nothing.
            event.target.value = '';
          }}
        />

        <span
          className={cn(
            'mx-auto mb-4 flex size-12 items-center justify-center rounded-full transition-colors max-sm:mx-0 max-sm:mb-0 max-sm:size-10 max-sm:shrink-0',
            dragging ? 'bg-primary-soft text-primary' : 'bg-surface text-ink-subtle shadow-xs',
          )}
        >
          <Upload size={20} strokeWidth={1.75} aria-hidden />
        </span>
        <div className="max-sm:min-w-0 max-sm:flex-1">
          <div
            className={cn(
              'text-[15px] font-semibold tracking-[-0.1px] text-ink max-sm:text-[14px]',
              unavailable && 'text-ink-muted',
            )}
          >
            {dragging ? 'Drop them here' : 'Add candidate CVs'}
          </div>
          {/* One or a hundred: the old wording only ever described the bulk
              case, which made uploading a single CV feel like the wrong tool. */}
          <p className="mx-auto mt-1.5 max-w-[380px] text-[13px] leading-[1.6] text-ink-muted max-sm:hidden">
            Drag in one CV or a whole folder of them. PDF or Word, up to {MAX_CV_FILES} files at a
            time.
          </p>
          <p className="mt-0.5 text-[12px] text-ink-muted sm:hidden">
            PDF or Word, up to {MAX_CV_FILES} at a time.
          </p>
        </div>
        <div className="mt-5 flex flex-wrap justify-center gap-2.5 max-sm:mt-0 max-sm:w-full max-sm:justify-stretch max-sm:[&>*]:flex-1">
          <Button
            variant={files.length === 0 ? 'primary' : 'ghost'}
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading || unavailable !== undefined}
            aria-describedby={unavailable ? 'cv-upload-unavailable' : undefined}
          >
            <FileText size={14} strokeWidth={2} /> Choose files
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
                refreshFreePlan();
              }}
              disabled={uploading || batchProblem !== null}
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
        {/* Not on a touchscreen, which has no select-all key and whose picker
            selects many with a tap each. */}
        <p className="mt-3 text-[12px] text-ink-subtle max-sm:hidden pointer-coarse:hidden">
          Whole folder? Open it in Choose files and press{' '}
          <span className="whitespace-nowrap">{SELECT_ALL}</span>.
        </p>
        {freePlan !== null && (
          <>
            <FreeCvsLeft cvs={freePlan.cvs} />
            <FreeCallsLeft calls={freePlan.aiPhoneScreens} />
          </>
        )}
      </div>

      {(batchProblem !== null || error !== null) && (
        <div className="border-t border-line-soft px-5 py-3.5">
          <p className="flex items-start gap-2 text-[13px] text-review">
            <CircleAlert size={15} strokeWidth={2} aria-hidden className="mt-0.5 shrink-0" />
            {/* The server's own wording. A 403 over the free allowance says how
                many are left, which is more useful than anything this screen
                could invent. */}
            <span>
              {batchProblem ?? error?.message}
              {batchProblem === null && error?.code === 'FREE_ALLOWANCE_EXHAUSTED' && (
                <>
                  {' '}
                  <PaidPlanLink />.
                </>
              )}
            </span>
          </p>
          {/* A reference is for reporting a fault. Running out of free CVs is
              not one, and a trace ID under it reads as if something broke. */}
          {error?.traceId && error.code !== 'FREE_ALLOWANCE_EXHAUSTED' && (
            <p className="mt-1 pl-[23px] text-[11px] text-ink-faint">
              Reference: <span className="font-mono">{error.traceId}</span>
            </p>
          )}
        </div>
      )}

      {addedIds.length > 0 && (
        <AnalysisProgress
          total={progress?.total ?? addedIds.length}
          done={progress?.done ?? 0}
          finished={progress?.finished ?? false}
          gaveUp={progress?.gaveUp ?? false}
          onDismiss={clearAdded}
        />
      )}

      {rows.length > 0 && (
        <>
          <ul className="max-h-80 divide-y divide-line-soft overflow-y-auto border-t border-line-soft">
            {rows.map((cv) => (
              <FileRow key={cv.key} cv={cv} onRemove={() => remove(cv.key)} busy={uploading} />
            ))}
          </ul>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line-soft bg-surface-muted px-5 py-3">
            {/* Not "results appear below": this card is on two screens now,
                and the candidate list is under it on only one of them. */}
            <p className="text-[12px] text-ink-muted">
              {uploading
                ? 'Uploading…'
                : pendingCount > 0
                  ? `${pendingCount} ${pendingCount === 1 ? 'file' : 'files'} to send.`
                  : `${rows.length} ${rows.length === 1 ? 'file was' : 'files were'} not added.`}
            </p>
            <div className="flex items-center gap-1.5">
              <Button variant="quiet" size="sm" onClick={reset} disabled={uploading}>
                <Trash2 size={13} strokeWidth={2} /> Clear list
              </Button>
            </div>
          </div>
        </>
      )}
    </Card>
  );
}

/**
 * What became of the CVs the card has sent, once the upload itself is over:
 * a spinner and a count while the worker reads them, then a tick.
 *
 * **Said to be safe to leave.** The reading happens on the server, and a
 * batch of a hundred takes minutes; an HR watching a list of file names has
 * nothing to do, and no reason to think they may go.
 */
function AnalysisProgress({
  total,
  done,
  finished,
  gaveUp,
  onDismiss,
}: {
  total: number;
  done: number;
  finished: boolean;
  gaveUp: boolean;
  onDismiss: () => void;
}) {
  const cvs = total === 1 ? 'CV' : 'CVs';
  return (
    <div className="flex items-start gap-3 border-t border-line-soft px-5 py-4" role="status">
      {finished ? (
        <Check size={18} strokeWidth={2.5} aria-hidden className="mt-0.5 shrink-0 text-primary" />
      ) : (
        <Loader
          size={18}
          strokeWidth={2}
          aria-hidden
          className={cn('mt-0.5 shrink-0 text-primary', !gaveUp && 'animate-spin')}
        />
      )}
      <div className="min-w-0 flex-1">
        <p className="text-[13px] font-semibold text-ink">
          {finished ? `All ${total} ${cvs} analysed` : `Analysing ${cvs}: ${done} of ${total} done`}
        </p>
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-active" aria-hidden>
          <div
            className="h-full rounded-full bg-primary transition-[width] duration-500 ease-out-quint"
            style={{ width: `${total === 0 ? 0 : Math.round((done / total) * 100)}%` }}
          />
        </div>
        <p className="mt-2 text-[12px] leading-[1.5] text-ink-muted">
          {finished
            ? 'The results are in the candidate lists.'
            : 'This carries on in the background, so you can leave this page. Each CV shows up in its candidate list once it is done.'}
        </p>
      </div>
      {finished && (
        <Button variant="quiet" size="sm" onClick={onDismiss} className="-my-1">
          Done
        </Button>
      )}
    </div>
  );
}

function FileRow({ cv, onRemove, busy }: { cv: PickedCv; onRemove: () => void; busy: boolean }) {
  return (
    <li className="flex items-start gap-3 px-5 py-3">
      <StateIcon state={cv.state} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          {/* `break-all`: a CV is often named after the candidate and can run
              long, and a name that overflows pushes the remove button off a
              phone screen. */}
          <span className="text-[13px] break-all text-ink">{cv.name}</span>
          <span className="text-[11px] text-ink-faint tabular-nums">{megabytes(cv.size)}</span>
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
      {/* Removing an added row would only hide it, the CV is already being
          screened, and the list below is where it lives now. */}
      {cv.state !== 'added' && (
        <Button
          variant="quiet"
          size="icon"
          onClick={onRemove}
          disabled={busy}
          aria-label={`Remove ${cv.name}`}
          className="-my-1"
        >
          <X size={14} strokeWidth={2} />
        </Button>
      )}
    </li>
  );
}

function StateIcon({ state }: { state: CvState }) {
  if (state === 'uploading') {
    return (
      <Loader size={15} strokeWidth={2} className="mt-0.5 shrink-0 animate-spin text-ink-faint" />
    );
  }
  if (state === 'added') {
    return <Check size={15} strokeWidth={2.5} className="mt-0.5 shrink-0 text-primary" />;
  }
  if (state === 'rejected' || state === 'failed') {
    return <CircleAlert size={15} strokeWidth={2} className="mt-0.5 shrink-0 text-review" />;
  }
  return <FileText size={15} strokeWidth={1.75} className="mt-0.5 shrink-0 text-ink-subtle" />;
}
