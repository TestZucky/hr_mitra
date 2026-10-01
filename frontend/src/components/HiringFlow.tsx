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
 * screening (third column) onto a bar over the three outcomes. Below `md` the
 * same boxes stacked, the outcomes as three lanes.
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

export function HiringFlow({ className }: { className?: string }) {
  return (
    <div className={className}>
      <ol aria-label="Steps" className="grid md:grid-cols-3">
        {TRUNK.map((node, index) => (
          <li key={node.label} className="relative flex flex-col items-center">
            <Box node={node} />
            {/* To the next box: down on a phone, across on a wide screen. */}
            {index < TRUNK.length - 1 && (
              <>
                <span aria-hidden className={cn('h-5 w-px md:hidden', LINE)} />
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

      {/* The fork, drawn on the grid's column centres (1/6, 1/2, 5/6): down
          from the screening, along a bar, and down into each outcome. */}
      <div aria-hidden className="relative h-10 md:h-12">
        <span className={cn('absolute top-0 left-1/2 h-full w-px md:hidden', LINE)} />
        <span className={cn('absolute top-0 left-5/6 hidden h-1/2 w-px md:block', LINE)} />
        <span className={cn('absolute top-1/2 right-1/6 left-1/6 hidden h-px md:block', LINE)} />
        {['left-1/6', 'left-1/2', 'left-5/6'].map((left) => (
          <span
            key={left}
            className={cn('absolute top-1/2 hidden h-1/2 w-px md:block', left, LINE)}
          />
        ))}
      </div>

      <ul aria-label="After screening" className="grid gap-3 md:grid-cols-3 md:gap-0">
        {BRANCHES.map((branch) => (
          <li
            key={branch.tone}
            className="flex flex-col items-center rounded-xl border border-line-soft p-3 md:border-0 md:p-0"
          >
            <span
              className={cn(
                'rounded-full border px-3 py-0.5 text-[12px] font-semibold',
                TONE[branch.tone],
              )}
            >
              {branch.label}
            </span>
            {branch.nodes.map((node) => (
              <span key={node.label} className="flex flex-col items-center">
                <span aria-hidden className="py-1 text-[14px] leading-none text-ink-subtle">
                  &darr;
                </span>
                <Box node={node} />
              </span>
            ))}
          </li>
        ))}
      </ul>

      <p className="mt-6 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-[12px] text-ink-muted">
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
