import { Download, Loader } from 'lucide-react';
import { useState } from 'react';
import { Button } from '@/components/ui/Button';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { fetchCvDownload } from '../api';

/**
 * The CV itself, one button, at the top of the page.
 *
 * **It was a card at the bottom.** A heading, a grey panel, a file icon and
 * the file's name, wrapped around the only thing on it anybody ever pressed,
 * and it sat *below* three panels analysing the very file it was offering, so
 * the one place you could read the original was the last place you reached.
 *
 * **The link is asked for on the click, not with the page.** It is signed and
 * lasts minutes, while a tab can sit open for hours, one minted at page load
 * is a download button that quietly stops working. Asking on the click is also
 * what makes the audit entry true: the server records that this HR opened this
 * CV, and a link minted for a page nobody clicked would record a download
 * nobody performed (T19.1).
 *
 * **`location.assign`, not `window.open`.** The URL only exists after a round
 * trip, and a window opened after an `await` is no longer part of the user's
 * gesture, mobile Safari blocks exactly that, which would make this button do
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

interface DownloadCvButtonProps {
  applicationId: string;
  /** Named on the button's accessible label, so a screen reader hears which
   * file is coming, the visible label has room for two words. */
  fileName: string;
  className?: string;
  goTo?: GoTo;
}

export function DownloadCvButton({
  applicationId,
  fileName,
  className,
  goTo = defaultGoTo,
}: DownloadCvButtonProps) {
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
    <div className={cn('text-right', className)}>
      <Button
        variant="ghost"
        onClick={download}
        disabled={working}
        aria-label={`Download ${fileName}`}
      >
        {working ? (
          <Loader size={13} strokeWidth={1.75} className="animate-spin" />
        ) : (
          <Download size={13} strokeWidth={1.75} />
        )}
        {/* Icon only on a phone, where the header row has no room left. */}
        <span className="max-sm:hidden">{working ? 'Preparing…' : 'Download CV'}</span>
      </Button>
      {error !== null && (
        <p role="alert" className="mt-1.5 text-[12px] text-reject">
          {error}
        </p>
      )}
    </div>
  );
}

function defaultGoTo(url: string): void {
  window.location.assign(url);
}
