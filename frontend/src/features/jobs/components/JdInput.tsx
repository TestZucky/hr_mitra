import { FilePlus2, FileText, X } from 'lucide-react';
import { useRef, useState, type DragEvent } from 'react';
import { Button } from '@/components/ui/Button';
import { Textarea } from '@/components/ui/FormControls';
import { cn } from '@/lib/cn';

/** What the server accepts, and what it refuses by reading rather than by name. */
const ACCEPT = '.pdf,.docx';

interface JdInputProps {
  file: File | null;
  onFileChange: (file: File | null) => void;
  text: string;
  onTextChange: (text: string) => void;
  error?: string;
  /** Drop the pasted half: the document is the only answer. */
  documentOnly?: boolean;
  /** What the empty text box suggests typing. */
  placeholder?: string;
}

/**
 * The job description: a document **or** pasted text.
 *
 * **It really is "or" now.** The form said so and then required both, the
 * upload was optional and the textarea was refused when empty, so the only way
 * through was to fill in both and the sentence between them was a lie. The API
 * no longer requires a pasted description, and `PUT /jobs/{id}/jd` reads the
 * document's text into an empty one, so either half is a complete answer.
 *
 * Whichever one is used disables the other, rather than letting somebody fill
 * in both and then discover which one won. The disabled half says why and can
 * be re-enabled by clearing the one in use, there is nothing here you cannot
 * take back.
 *
 * **`documentOnly` takes the pasted half away entirely**, for the screen a new
 * account lands on: one field, one answer, nothing to choose between. The
 * screen that uses it has no other field somebody could be typing into, and a
 * textarea the size of a job post is not a first impression.
 */
export function JdInput({
  file,
  onFileChange,
  text,
  onTextChange,
  error,
  documentOnly = false,
  placeholder = 'Paste the full job description here…',
}: JdInputProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const typing = text.trim() !== '';
  const attached = file !== null;

  const take = (chosen: File | undefined) => {
    if (chosen) onFileChange(chosen);
  };

  return (
    <div>
      {attached ? (
        <div className="flex items-center gap-3 rounded-control border border-primary-line bg-primary-tint px-4 py-3.5">
          <FileText size={18} strokeWidth={1.75} className="shrink-0 text-primary" aria-hidden />
          <div className="min-w-0 flex-1">
            <div className="truncate text-[13px] font-medium text-ink">{file.name}</div>
            <div className="text-[12px] text-ink-muted">
              We'll read the requirements out of this.
            </div>
          </div>
          <Button
            variant="quiet"
            size="icon"
            aria-label={`Remove ${file.name}`}
            onClick={() => {
              onFileChange(null);
              // Cleared, so picking the same file again still fires a change,
              // the usual way a re-pick after a removal silently does nothing.
              if (inputRef.current) inputRef.current.value = '';
            }}
          >
            <X size={15} strokeWidth={2} />
          </Button>
        </div>
      ) : (
        <div
          onDragOver={(event: DragEvent) => {
            // Without this the browser opens the file instead of letting the
            // page have it, and no drop event is ever fired.
            event.preventDefault();
            if (!typing) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event: DragEvent) => {
            event.preventDefault();
            setDragging(false);
            if (!typing) take(event.dataTransfer.files[0]);
          }}
          className={cn(
            'rounded-control border border-dashed px-5 py-7 text-center transition-colors',
            typing
              ? 'border-line bg-surface-muted'
              : dragging
                ? 'border-primary bg-primary-tint'
                : 'border-line-strong bg-surface-muted hover:border-primary hover:bg-primary-tint/50',
          )}
        >
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPT}
            className="sr-only"
            aria-label="Job description document"
            disabled={typing}
            // The file itself, not its name: the name is for showing, and the
            // server decides what the file is by reading it.
            onChange={(event) => take(event.target.files?.[0])}
          />
          <FilePlus2
            size={26}
            strokeWidth={1.4}
            aria-hidden
            className={cn('mx-auto mb-2.5', typing ? 'text-ink-faint' : 'text-ink-subtle')}
          />
          {typing ? (
            <p className="text-[13px] text-ink-muted">
              Clear the text below to attach a document instead.
            </p>
          ) : (
            <>
              <Button variant="ghost" onClick={() => inputRef.current?.click()}>
                Choose a file
              </Button>
              <p className="mt-2.5 text-[12px] text-ink-subtle">
                or drop it here (PDF or Word, up to 5 MB)
              </p>
            </>
          )}
        </div>
      )}

      {!documentOnly && (
        <>
          <div className="my-4 flex items-center gap-3" aria-hidden>
            <span className="h-px flex-1 bg-line" />
            <span className="text-[11px] font-medium tracking-[0.5px] text-ink-subtle uppercase">
              or
            </span>
            <span className="h-px flex-1 bg-line" />
          </div>

          <Textarea
            aria-label="Job description"
            value={text}
            onChange={(event) => onTextChange(event.target.value)}
            disabled={attached}
            aria-invalid={error ? true : undefined}
            placeholder={
              attached ? 'Remove the document above to paste the description instead.' : placeholder
            }
            className="h-44"
          />
        </>
      )}
      {error && (
        <p role="alert" className="mt-1.5 text-[12px] text-reject">
          {error}
        </p>
      )}
    </div>
  );
}
