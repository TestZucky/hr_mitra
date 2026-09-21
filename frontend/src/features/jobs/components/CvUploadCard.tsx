import { Check, Upload } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';

type UploadState = 'idle' | 'uploading' | 'done';

const FAKE_UPLOAD_MS = 1800;

/** Bulk CV picker. The upload itself is simulated until the backend exists. */
export function CvUploadCard() {
  const [state, setState] = useState<UploadState>('idle');
  const fileInputRef = useRef<HTMLInputElement>(null);
  const timerRef = useRef<number | undefined>(undefined);

  useEffect(() => () => window.clearTimeout(timerRef.current), []);

  const handleFilesSelected = () => {
    setState('uploading');
    timerRef.current = window.setTimeout(() => setState('done'), FAKE_UPLOAD_MS);
  };

  return (
    <Card
      className={cn(
        'mb-5 flex gap-4 px-5 py-4 max-sm:flex-col max-sm:px-4 sm:items-center',
        state === 'done' ? 'border-primary-soft' : 'border-dashed border-line-strong',
      )}
    >
      <div className="flex-1">
        {state === 'done' ? (
          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5" role="status">
            <Check size={16} strokeWidth={2} className="shrink-0 text-primary" />
            <span className="text-[13px] font-medium text-primary">
              CVs uploaded and queued for screening
            </span>
            <span className="text-[12px] text-ink-muted">
              — results will appear below as screening completes
            </span>
          </div>
        ) : (
          <>
            <div className="text-[13px] font-medium text-ink">Bulk CV Upload</div>
            <div className="mt-0.5 text-[12px] text-ink-muted">
              Upload multiple CVs to screen automatically. PDF or DOCX. Max 50 files.
            </div>
          </>
        )}
      </div>

      <input
        ref={fileInputRef}
        type="file"
        multiple
        accept=".pdf,.docx"
        className="hidden"
        onChange={handleFilesSelected}
      />
      <Button
        onClick={() => fileInputRef.current?.click()}
        disabled={state === 'uploading'}
        className="max-sm:justify-center"
      >
        {state === 'uploading' ? (
          <>
            <span className="inline-block animate-spin">↻</span> Uploading…
          </>
        ) : (
          <>
            <Upload size={14} strokeWidth={2} /> Upload CVs
          </>
        )}
      </Button>
    </Card>
  );
}
