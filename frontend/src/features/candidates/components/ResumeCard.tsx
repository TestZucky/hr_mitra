import { Download, FileText, Loader } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { ApiError } from '@/lib/api';
import { fetchCvDownload } from '../api';

/**
 * The CV itself.
 *
 * **The link is asked for on the click, not with the page.** It is signed and
 * lasts minutes, while a tab can sit open for hours — one minted at page load
 * is a download button that quietly stops working. Asking on the click is also
 * what makes the audit entry true: the server records that this HR opened this
 * CV, and a link minted for a page nobody clicked would record a download
 * nobody performed (T19.1).
 *
 * **`location.assign`, not `window.open`.** The URL only exists after a round
 * trip, and a window opened after an `await` is no longer part of the user's
 * gesture — mobile Safari blocks exactly that, which would make this button do
 * nothing on a phone. Assigning works everywhere, and the page stays where it
 * is because the file arrives as an attachment: the `Content-Disposition` is
 * signed into the URL, so it is not something the holder of a link can change.
 *
 * **There is no preview.** These files come from outside and are served from
 * storage on another origin; rendering one in a frame is the thing the
 * attachment header exists to prevent.
 */

/** Overridable so a test can watch where this sends the browser without the
 * suite navigating away from itself. */
export type GoTo = (url: string) => void;

interface ResumeCardProps {
  applicationId: string;
  fileName: string;
  goTo?: GoTo;
}

export function ResumeCard({ applicationId, fileName, goTo = defaultGoTo }: ResumeCardProps) {
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const download = () => {
    setWorking(true);
    setError(null);
    fetchCvDownload(applicationId)
      .then(({ url }) => goTo(url))
      .catch((cause: unknown) => {
        setError(cause instanceof ApiError ? cause.message : 'Could not fetch the CV. Try again.');
      })
      // Always: the page is still here afterwards, because the file arrives as
      // a download rather than as a navigation.
      .finally(() => setWorking(false));
  };

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-3.5">
        <h2 className="text-[13px] font-medium text-ink">Resume</h2>
        <Button variant="ghost" onClick={download} disabled={working}>
          {working ? (
            <Loader size={13} strokeWidth={1.75} className="animate-spin" />
          ) : (
            <Download size={13} strokeWidth={1.75} />
          )}
          {working ? 'Preparing…' : 'Download CV'}
        </Button>
      </div>
      <div className="flex min-h-[120px] items-center justify-center bg-surface-muted p-6 text-center">
        <div>
          <FileText size={28} strokeWidth={1.25} className="mx-auto mb-2 text-ink-faint" />
          <div className="text-[13px] wrap-anywhere text-ink-muted">{fileName}</div>
          {error !== null && (
            <div role="alert" className="mt-2 text-[12px] text-reject">
              {error}
            </div>
          )}
        </div>
      </div>
    </Card>
  );
}

function defaultGoTo(url: string): void {
  window.location.assign(url);
}
