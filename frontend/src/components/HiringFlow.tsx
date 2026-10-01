import {
  CircleX,
  FilePlus2,
  FileSearch,
  Hand,
  UploadCloud,
  UserCheck,
  Video,
  type LucideIcon,
} from 'lucide-react';
import { cn } from '@/lib/cn';

/**
 * The hiring flow as a picture, the same on the landing page and the overview:
 * three steps in a row, then the screening forks three ways. **Pass** goes on
 * to the AI interview call by itself (D23), **Review** waits for the HR, and
 * **Reject** ends there. One label per box: the drawing is the explanation.
 *
 * From `md` a tree on a three-column grid, the fork dropping from the
 * screening (third column) onto a bar over the three outcomes. Below `md` a
 * left-aligned timeline: one rail through the icons, the outcomes hanging off
 * its end.
 */

type Tone = 'pass' | 'review' | 'reject';

interface Node {
  icon: LucideIcon;
  label: string;
  /** Happens without the HR doing anything. */
  auto?: boolean;
  tone?: Tone;
}

const TRUNK: Node[] = [
  { icon: FilePlus2, label: 'Create an opening' },
  { icon: UploadCloud, label: 'Add CVs' },
  { icon: FileSearch, label: 'AI screening', auto: true },
];

const BRANCHES: { tone: Tone; label: string; nodes: Node[] }[] = [
  {
    tone: 'pass',
    label: 'Pass',
    nodes: [
      { icon: Video, label: 'AI interview call', auto: true },
      { icon: UserCheck, label: 'Result to you', auto: true },
    ],
  },
  {
    tone: 'review',
    label: 'Review',
    nodes: [{ icon: Hand, label: 'Needs your input', tone: 'review' }],
  },
  {
    tone: 'reject',
    label: 'Reject',
    nodes: [{ icon: CircleX, label: 'Ends here', tone: 'reject' }],
  },
];

const TONE: Record<Tone, string> = {
  pass: 'border-pass-line bg-pass-tint text-pass',
  review: 'border-review-line bg-review-tint text-review',
  reject: 'border-reject-line bg-reject-tint text-reject',
};

const LINE = 'bg-line-strong';

const TONE_LINE: Record<Tone, string> = {
  pass: 'bg-pass-line',
  review: 'bg-review-line',
  reject: 'bg-reject-line',
};

/** Where the phone's rail runs: through the centre of each box's icon
 * (1px border, 6px padding, half of a 36px circle). */
const RAIL = 'ml-6';

export function HiringFlow({ className }: { className?: string }) {
  return (
    <div className={className}>
      <ol aria-label="Steps" className="grid md:grid-cols-3">
        {TRUNK.map((node, index) => (
          <li key={node.label} className="relative flex flex-col items-start md:items-center">
            <Box node={node} />
            {/* To the next box: the rail down on a phone, an arrow across on a wide screen. */}
            {index < TRUNK.length - 1 && (
              <>
                <span aria-hidden className={cn('h-4 w-px md:hidden', RAIL, LINE)} />
                <span
                  aria-hidden
                  className="absolute top-1/2 -right-3 hidden -translate-y-1/2 text-[16px] text-ink-subtle md:block"
                >
                  &rarr;
                </span>
              </>
            )}
          </li>
        ))}
      </ol>

      {/* The fork. On a phone the rail just carries on down; on a wide screen
          it is drawn on the grid's column centres (1/6, 1/2, 5/6): down from
          the screening, along a bar, and down into each outcome. */}
      <div aria-hidden className="relative h-4 md:h-12">
        <span className={cn('absolute top-0 h-full w-px md:hidden', RAIL, LINE)} />
        <span className={cn('absolute top-0 left-5/6 hidden h-1/2 w-px md:block', LINE)} />
        <span className={cn('absolute top-1/2 right-1/6 left-1/6 hidden h-px md:block', LINE)} />
        {['left-1/6', 'left-1/2', 'left-5/6'].map((left) => (
          <span
            key={left}
            className={cn('absolute top-1/2 hidden h-1/2 w-px md:block', left, LINE)}
          />
        ))}
      </div>

      {/* On a phone each outcome hangs off the rail like a tree (├ └), the
          rail stopping at the last one; on a wide screen, three columns. */}
      <ul aria-label="After screening" className={cn('md:ml-0 md:grid md:grid-cols-3', RAIL)}>
        {BRANCHES.map((branch) => (
          <li
            key={branch.tone}
            className="group relative flex flex-col items-start pb-5 pl-6 last:pb-0 md:items-center md:p-0"
          >
            <span
              aria-hidden
              className={cn('absolute top-0 left-0 h-full w-px group-last:h-3 md:hidden', LINE)}
            />
            <span
              aria-hidden
              className={cn('absolute top-3 left-0 h-px w-5 md:hidden', TONE_LINE[branch.tone])}
            />
            <span
              className={cn(
                'rounded-full border px-3 py-0.5 text-[12px] font-semibold',
                TONE[branch.tone],
              )}
            >
              {branch.label}
            </span>
            {branch.nodes.map((node) => (
              <span key={node.label} className="flex flex-col items-start md:items-center">
                <span
                  aria-hidden
                  className="py-1 pl-[20px] text-[14px] leading-none text-ink-subtle md:pl-0"
                >
                  &darr;
                </span>
                <Box node={node} />
              </span>
            ))}
          </li>
        ))}
      </ul>

      <p className="mt-6 flex flex-wrap items-center justify-start gap-x-4 gap-y-1 text-[12px] text-ink-muted md:justify-center">
        <span className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-full bg-primary" /> Automatic
        </span>
        <span className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-full border border-primary-line bg-primary-tint" /> You
        </span>
      </p>
    </div>
  );
}

function Box({ node }: { node: Node }) {
  const Icon = node.icon;
  const circle = node.tone
    ? TONE[node.tone]
    : node.auto
      ? 'border-primary bg-primary text-white'
      : 'border-primary-line bg-primary-tint text-primary';

  return (
    <span className="flex items-center gap-2.5 rounded-xl border border-line bg-surface py-1.5 pr-4 pl-1.5 shadow-xs">
      <span
        className={cn(
          'flex size-9 shrink-0 items-center justify-center rounded-full border',
          circle,
        )}
      >
        <Icon size={17} strokeWidth={1.9} />
      </span>
      <span className="text-[13.5px] font-semibold whitespace-nowrap text-ink">{node.label}</span>
    </span>
  );
}
