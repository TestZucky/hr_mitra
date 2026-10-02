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
 * The hiring flow as a running pipeline, for the landing page: the same steps
 * and the same fork as `HiringFlow` on the overview, with CVs travelling the
 * rails and sorting themselves into Pass, Review and Reject. The drawing is
 * complete with the motion removed; the CVs are only a demonstration of it.
 *
 * Two layouts of one drawing: from `md` the trunk runs across and the fork
 * fans out to the right, below `md` the trunk runs down the left and each
 * outcome hangs off it as a row, so nothing has to shrink or scroll sideways.
 *
 * The CVs are SMIL (`animateMotion`) so they follow the rails exactly; CSS
 * cannot stop SMIL, so the group carrying them is removed under reduced
 * motion instead. Negative `begin` offsets put them mid-journey on the first
 * frame rather than parked at the SVG's origin.
 */

type Tone = 'you' | 'auto' | 'review' | 'reject';
type Lane = 'pass' | 'review' | 'reject';

interface Step {
  icon: LucideIcon;
  label: string;
  sub?: string;
  tone: Tone;
  x: number;
  y: number;
  /** Where the label sits: under the circle, or beside it on the phone's trunk. */
  labelAt: 'below' | 'right';
}

interface Layout {
  width: number;
  height: number;
  radius: number;
  trunk: string;
  /** Each CV's way on from the screening, from the fork to its outcome. */
  lanes: Record<Lane, string>;
  /**
   * Where lanes share a stretch of rail (the phone's spine), it is drawn once
   * in the neutral line and each lane is coloured only from where it leaves.
   */
  spine?: string;
  rails?: Record<Lane, string>;
  badges: Record<Lane, { x: number; y: number }>;
  steps: Step[];
}

const ICONS = {
  create: FilePlus2,
  upload: UploadCloud,
  screen: FileSearch,
  call: Video,
  result: UserCheck,
  review: Hand,
  reject: CircleX,
};

const WIDE: Layout = {
  width: 960,
  height: 330,
  radius: 24,
  trunk: 'M80,165 H460',
  lanes: {
    pass: 'M460,165 C520,165 520,60 580,60 H880',
    review: 'M460,165 H720',
    reject: 'M460,165 C520,165 520,270 580,270 H720',
  },
  badges: { pass: { x: 620, y: 60 }, review: { x: 620, y: 165 }, reject: { x: 620, y: 270 } },
  steps: [
    {
      icon: ICONS.create,
      label: 'Create an opening',
      sub: 'You',
      tone: 'you',
      x: 80,
      y: 165,
      labelAt: 'below',
    },
    {
      icon: ICONS.upload,
      label: 'Add CVs',
      sub: 'You',
      tone: 'you',
      x: 270,
      y: 165,
      labelAt: 'below',
    },
    {
      icon: ICONS.screen,
      label: 'AI screening',
      sub: 'Automatic',
      tone: 'auto',
      x: 460,
      y: 165,
      labelAt: 'below',
    },
    { icon: ICONS.call, label: 'AI interview call', tone: 'auto', x: 720, y: 60, labelAt: 'below' },
    { icon: ICONS.result, label: 'Result to you', tone: 'auto', x: 880, y: 60, labelAt: 'below' },
    {
      icon: ICONS.review,
      label: 'Needs your input',
      tone: 'review',
      x: 720,
      y: 165,
      labelAt: 'below',
    },
    { icon: ICONS.reject, label: 'Ends here', tone: 'reject', x: 720, y: 270, labelAt: 'below' },
  ],
};

const NARROW: Layout = {
  width: 360,
  height: 520,
  radius: 22,
  trunk: 'M40,34 V214',
  lanes: {
    pass: 'M40,214 V259 Q40,284 65,284 H300',
    review: 'M40,214 V349 Q40,374 65,374 H180',
    reject: 'M40,214 V439 Q40,464 65,464 H180',
  },
  spine: 'M40,214 V439',
  rails: {
    pass: 'M40,259 Q40,284 65,284 H300',
    review: 'M40,349 Q40,374 65,374 H180',
    reject: 'M40,439 Q40,464 65,464 H180',
  },
  badges: { pass: { x: 108, y: 284 }, review: { x: 108, y: 374 }, reject: { x: 108, y: 464 } },
  steps: [
    {
      icon: ICONS.create,
      label: 'Create an opening',
      sub: 'You',
      tone: 'you',
      x: 40,
      y: 34,
      labelAt: 'right',
    },
    {
      icon: ICONS.upload,
      label: 'Add CVs',
      sub: 'You',
      tone: 'you',
      x: 40,
      y: 124,
      labelAt: 'right',
    },
    {
      icon: ICONS.screen,
      label: 'AI screening',
      sub: 'Automatic',
      tone: 'auto',
      x: 40,
      y: 214,
      labelAt: 'right',
    },
    {
      icon: ICONS.call,
      label: 'AI interview call',
      tone: 'auto',
      x: 180,
      y: 284,
      labelAt: 'below',
    },
    { icon: ICONS.result, label: 'Result to you', tone: 'auto', x: 300, y: 284, labelAt: 'below' },
    {
      icon: ICONS.review,
      label: 'Needs your input',
      tone: 'review',
      x: 180,
      y: 374,
      labelAt: 'below',
    },
    { icon: ICONS.reject, label: 'Ends here', tone: 'reject', x: 180, y: 464, labelAt: 'below' },
  ],
};

const CIRCLE: Record<Tone, string> = {
  you: 'fill-primary-tint stroke-primary-line',
  auto: 'fill-primary stroke-primary',
  review: 'fill-review-tint stroke-review-line',
  reject: 'fill-reject-tint stroke-reject-line',
};

const GLYPH: Record<Tone, string> = {
  you: 'text-primary',
  auto: 'text-white',
  review: 'text-review',
  reject: 'text-reject',
};

const LANE: Record<Lane, { label: string; rail: string; badge: string; text: string }> = {
  pass: {
    label: 'PASS',
    rail: 'stroke-pass-line',
    badge: 'fill-pass-tint stroke-pass-line',
    text: 'fill-pass',
  },
  review: {
    label: 'REVIEW',
    rail: 'stroke-review-line',
    badge: 'fill-review-tint stroke-review-line',
    text: 'fill-review',
  },
  reject: {
    label: 'REJECT',
    rail: 'stroke-reject-line',
    badge: 'fill-reject-tint stroke-reject-line',
    text: 'fill-reject',
  },
};

/** One CV every 1.5s, most of them through to the call, as most shortlists go. */
const CVS: Lane[] = ['pass', 'reject', 'pass', 'review'];
const JOURNEY_SECONDS = 6;

const DESCRIPTION =
  'You create an opening and add CVs. The AI screens every CV. Pass goes on to an AI interview call and the result comes to you, Review waits for your input, Reject ends there.';

export function HiringPipeline({ className }: { className?: string }) {
  return (
    <div className={className}>
      <Drawing layout={WIDE} className="hidden md:block" />
      <Drawing layout={NARROW} className="mx-auto max-w-[400px] md:hidden" />
    </div>
  );
}

function Drawing({ layout, className }: { layout: Layout; className: string }) {
  const { radius } = layout;
  const screening = layout.steps[2];
  const trunk = layout.trunk;

  return (
    <svg
      viewBox={`0 0 ${layout.width} ${layout.height}`}
      role="img"
      aria-label={DESCRIPTION}
      className={cn('h-auto w-full overflow-visible', className)}
    >
      <path
        d={`${trunk} ${layout.spine ?? ''}`}
        className="fill-none stroke-line-strong"
        strokeWidth={1.5}
      />
      {(Object.keys(LANE) as Lane[]).map((lane) => (
        <path
          key={lane}
          d={(layout.rails ?? layout.lanes)[lane]}
          className={cn('fill-none', LANE[lane].rail)}
          strokeWidth={1.5}
        />
      ))}

      <g className="motion-reduce:hidden">
        {CVS.map((lane, index) => (
          <g key={index}>
            <rect
              x={-13}
              y={-9}
              width={26}
              height={18}
              rx={4}
              className="fill-surface stroke-line-strong"
            />
            <path
              d="M-7,-3 H7 M-7,3 H3"
              className="stroke-ink-subtle"
              strokeWidth={1.4}
              strokeLinecap="round"
            />
            <animateMotion
              dur={`${JOURNEY_SECONDS}s`}
              begin={`-${(index * JOURNEY_SECONDS) / CVS.length}s`}
              repeatCount="indefinite"
              path={`${trunk} ${layout.lanes[lane].replace(/^M[\d.]+,[\d.]+/, '')}`}
            />
          </g>
        ))}
      </g>

      {(Object.keys(LANE) as Lane[]).map((lane) => {
        const { x, y } = layout.badges[lane];
        return (
          <g key={lane}>
            <rect
              x={x - 32}
              y={y - 11}
              width={64}
              height={22}
              rx={11}
              className={LANE[lane].badge}
            />
            <text
              x={x}
              y={y + 4}
              textAnchor="middle"
              className={cn('text-[11px] font-bold tracking-[0.5px]', LANE[lane].text)}
            >
              {LANE[lane].label}
            </text>
          </g>
        );
      })}

      <circle
        cx={screening.x}
        cy={screening.y}
        r={radius}
        className="origin-center animate-ripple fill-none stroke-primary [transform-box:fill-box] motion-reduce:hidden"
        strokeWidth={2}
      />

      {layout.steps.map((step) => (
        <Node key={step.label} step={step} radius={radius} />
      ))}
    </svg>
  );
}

function Node({ step, radius }: { step: Step; radius: number }) {
  const Icon = step.icon;
  const right = step.labelAt === 'right';
  const labelX = right ? step.x + radius + 14 : step.x;
  const labelY = right ? step.y + (step.sub ? -2 : 5) : step.y + radius + 22;

  return (
    <g>
      <circle cx={step.x} cy={step.y} r={radius} className={CIRCLE[step.tone]} strokeWidth={1.5} />
      <Icon
        x={step.x - 9}
        y={step.y - 9}
        size={18}
        strokeWidth={1.9}
        className={GLYPH[step.tone]}
        aria-hidden
      />
      <text
        x={labelX}
        y={labelY}
        textAnchor={right ? 'start' : 'middle'}
        className="fill-ink text-[14px] font-semibold"
      >
        {step.label}
      </text>
      {step.sub && (
        <text
          x={labelX}
          y={labelY + 17}
          textAnchor={right ? 'start' : 'middle'}
          className="fill-ink-subtle text-[12px] font-medium"
        >
          {step.sub}
        </text>
      )}
    </g>
  );
}
