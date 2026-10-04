import { cn } from '@/lib/cn';
import type { Screen } from '../screens';

/**
 * One product screen, framed like a window so it reads as the app rather than
 * as part of the page around it. Width and height are given so the space is
 * held before the image arrives (no layout shift), and it loads only as the
 * reader scrolls to it.
 */
export function ScreenFigure({
  screen,
  caption = true,
  className,
}: {
  screen: Screen;
  /** Off where the page around it says what the screen shows. */
  caption?: boolean;
  className?: string;
}) {
  return (
    <figure className={cn('flex flex-col', className)}>
      <div className="overflow-hidden rounded-xl border border-line bg-surface shadow-[0_12px_40px_-12px_rgba(0,0,0,0.18)]">
        <div
          aria-hidden
          className="flex gap-1.5 border-b border-line-soft bg-surface-muted px-3 py-2"
        >
          <span className="size-2.5 rounded-full bg-line-strong" />
          <span className="size-2.5 rounded-full bg-line-strong" />
          <span className="size-2.5 rounded-full bg-line-strong" />
        </div>
        {/* A link to the full-size image: shrunk to a phone's width, the
            screen's own text is too small to read. Relative, so its hidden
            label stays inside it: in the tour's swiping row, which is not
            positioned, it otherwise escaped the row's clipping and made the
            page 1074px wide on a phone. */}
        <a href={screen.src} target="_blank" rel="noreferrer" className="relative block">
          <span className="sr-only">Open the full-size screen</span>
          <img
            src={screen.src}
            width={screen.width}
            height={screen.height}
            alt={screen.alt}
            loading="lazy"
            decoding="async"
            className="block h-auto w-full"
          />
          {/* Each screen is cut to the same height: the cut fades out rather
              than slicing a row in half. */}
          <span
            aria-hidden
            className="absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-surface to-transparent"
          />
        </a>
      </div>
      {caption && (
        <figcaption className="mt-3 text-[14px] leading-[1.6] text-ink-muted">
          {screen.caption}
        </figcaption>
      )}
    </figure>
  );
}
