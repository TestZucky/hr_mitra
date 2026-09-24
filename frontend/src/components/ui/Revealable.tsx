import { ChevronDown } from 'lucide-react';
import { useId, useState, type ReactNode } from 'react';
import { cn } from '@/lib/cn';

/**
 * A finding, with the CV's own words one click away (T39.5).
 *
 * **Still there, not always open.** Every finding on the candidate page is
 * backed by a quote, and showing all of them at once made the page a wall of
 * block quotes. The finding reads on its own; the arrow says there is more,
 * and the quote opens under it. A real button with `aria-expanded`, so it works
 * from the keyboard and a screen reader says whether it is open.
 *
 * With no detail it is just the label — an arrow that opens nothing would be a
 * promise the finding cannot keep.
 */

interface RevealableProps {
  label: ReactNode;
  /** What opens under the label: the CV's words, as quoted. */
  detail: string | null;
  /** Always shown, between the label and the detail — so the quote opens at
   * the end of what it backs, not in the middle of it. */
  children?: ReactNode;
  className?: string;
}

export function Revealable({ label, detail, children, className }: RevealableProps) {
  const [open, setOpen] = useState(false);
  const id = useId();

  if (!detail)
    return (
      <div className={className}>
        {label}
        {children}
      </div>
    );

  return (
    <div className={className}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((previous) => !previous)}
        // **Inline, not a flex box**, so the label wraps like the sentence it
        // is and the arrow follows its last word. As a box, the label was
        // sized on its own and the arrow parked at its right edge — beside a
        // wrapped line, far from the words it belongs to.
        className="-mx-1 cursor-pointer rounded-sm px-1 text-left hover:bg-surface-hover"
      >
        {label}
        <ChevronDown
          size={14}
          strokeWidth={2}
          aria-hidden
          className={cn(
            'ml-1 inline-block align-[-2px] text-ink-subtle transition-transform motion-reduce:transition-none',
            open && 'rotate-180',
          )}
        />
        <span className="sr-only">{open ? 'Hide the CV’s words' : 'Show the CV’s words'}</span>
      </button>
      {children}
      {open && (
        <q
          id={id}
          className="mt-1 block border-l-2 border-line pl-2 text-[12px] leading-[1.55] text-ink-muted"
        >
          {detail}
        </q>
      )}
    </div>
  );
}
