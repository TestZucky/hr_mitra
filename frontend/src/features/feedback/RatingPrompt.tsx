import { Angry, Check, Frown, Laugh, Meh, Smile, X, type LucideIcon } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Button } from '@/components/ui/Button';
import { hasSeenTutorial } from '@/features/tutorial/tutorialStorage';
import { cn } from '@/lib/cn';
import { fetchRatingPrompt, sendRating } from './api';
import { onMilestoneMaybeReached } from './milestones';
import { ReportDialog } from './ReportButton';

/** Worst to best. The labels are for a screen reader; the faces say it. */
const FACES: { rating: number; label: string; icon: LucideIcon; tone: string }[] = [
  { rating: 1, label: 'Very unhappy', icon: Angry, tone: 'hover:text-reject hover:bg-reject-tint' },
  { rating: 2, label: 'Unhappy', icon: Frown, tone: 'hover:text-reject hover:bg-reject-tint' },
  { rating: 3, label: 'Okay', icon: Meh, tone: 'hover:text-review hover:bg-review-tint' },
  { rating: 4, label: 'Happy', icon: Smile, tone: 'hover:text-pass hover:bg-pass-tint' },
  { rating: 5, label: 'Very happy', icon: Laugh, tone: 'hover:text-pass hover:bg-pass-tint' },
];

/** Long enough to read "Thanks", short enough not to linger. */
const THANKS_MS = 2500;

/**
 * "How is it going?", five faces and nothing to type, at a milestone: the
 * first CV, then 25, then 100. Each is asked once, and closing it counts as an
 * answer, so it never nags.
 *
 * **Faces, not a review form**: people write reviews when they are unhappy and
 * skip them otherwise, and a tap costs nothing. An unhappy face offers, and
 * only offers, a way to say why.
 *
 * Mounted once in the shell. It asks the API on load and whenever a screen
 * says a milestone may have been reached (`mayHaveReachedMilestone`).
 */
export function RatingPrompt() {
  const [milestone, setMilestone] = useState<number | null>(null);
  const [rated, setRated] = useState<number | null>(null);
  const [explaining, setExplaining] = useState(false);

  const ask = useCallback(() => {
    // A prompt that cannot be fetched is a prompt not shown; nothing to report.
    fetchRatingPrompt()
      .then(setMilestone)
      .catch(() => {});
  }, []);

  useEffect(() => {
    // Not on top of the first-run tour: one thing at a time on a new device.
    // The next upload asks again.
    if (hasSeenTutorial()) ask();
    return onMilestoneMaybeReached(ask);
  }, [ask]);

  const unhappy = rated !== null && rated <= 2;

  useEffect(() => {
    if (rated === null || unhappy) return;
    const timer = setTimeout(() => {
      setMilestone(null);
      setRated(null);
    }, THANKS_MS);
    return () => clearTimeout(timer);
  }, [rated, unhappy]);

  if (milestone === null) return null;

  const answer = (rating: number | null) => {
    void sendRating(milestone, rating).catch(() => {});
    if (rating === null) setMilestone(null);
    else setRated(rating);
  };

  const done = () => {
    setMilestone(null);
    setRated(null);
    setExplaining(false);
  };

  return (
    <>
      <section
        aria-label="Rate HR Mitra"
        className="fixed right-4 bottom-4 z-40 w-[min(340px,calc(100vw-2rem))] rounded-md border border-line/70 bg-surface p-4 shadow-lg motion-safe:animate-lift-in"
      >
        {rated === null ? (
          <>
            <div className="flex items-start justify-between gap-3">
              <p className="text-[14px] font-semibold text-ink">How is HR Mitra working for you?</p>
              <button
                type="button"
                aria-label="Not now"
                onClick={() => answer(null)}
                className="-mt-1 -mr-1 flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-control text-ink-subtle hover:bg-surface-hover hover:text-ink touch:size-10"
              >
                <X size={15} strokeWidth={2} aria-hidden />
              </button>
            </div>
            <div className="mt-3 flex justify-between gap-1">
              {FACES.map(({ rating, label, icon: Icon, tone }) => (
                <button
                  key={rating}
                  type="button"
                  aria-label={label}
                  title={label}
                  onClick={() => answer(rating)}
                  className={cn(
                    'flex size-11 cursor-pointer items-center justify-center rounded-full text-ink-subtle transition-[color,background-color,transform] duration-150 hover:scale-110 active:scale-95',
                    tone,
                  )}
                >
                  <Icon size={26} strokeWidth={1.6} aria-hidden />
                </button>
              ))}
            </div>
          </>
        ) : unhappy ? (
          <div>
            <p className="text-[14px] font-semibold text-ink">Sorry it is not working well.</p>
            <p className="mt-1 text-[13px] text-ink-muted">
              One line on what went wrong helps us fix it. Only if you want to.
            </p>
            <div className="mt-3 flex justify-end gap-2">
              <Button variant="ghost" size="sm" onClick={done}>
                No thanks
              </Button>
              <Button size="sm" onClick={() => setExplaining(true)}>
                Tell us
              </Button>
            </div>
          </div>
        ) : (
          <p className="flex items-center gap-2 text-[14px] font-medium text-ink" role="status">
            <Check size={16} strokeWidth={2.25} className="text-primary" aria-hidden />
            Thanks, that helps.
          </p>
        )}
      </section>
      {explaining && <ReportDialog topic="GENERAL" onClose={done} />}
    </>
  );
}
