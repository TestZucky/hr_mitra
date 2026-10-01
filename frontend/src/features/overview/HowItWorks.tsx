import {
  ChevronDown,
  FilePlus2,
  FileSearch,
  UploadCloud,
  UserCheck,
  Video,
  type LucideIcon,
} from 'lucide-react';
import { useId, useState } from 'react';
import { Card } from '@/components/ui/Card';
import { cn } from '@/lib/cn';

type Tone = 'pass' | 'review' | 'reject' | 'neutral';

interface Step {
  icon: LucideIcon;
  title: string;
  /** Whether the HR does it or it happens on its own. */
  who: 'you' | 'auto';
  chips: { label: string; tone: Tone }[];
}

/**
 * The whole flow, so nobody is surprised that a candidate who passes is sent
 * an AI interview call without anybody clicking (D23). In the order it
 * happens; the chips say what comes out of each step.
 */
const STEPS: Step[] = [
  {
    icon: FilePlus2,
    title: 'Create an opening',
    who: 'you',
    chips: [{ label: 'Job description', tone: 'neutral' }],
  },
  {
    icon: UploadCloud,
    title: 'Upload CVs',
    who: 'you',
    chips: [{ label: 'PDF or Word', tone: 'neutral' }],
  },
  {
    icon: FileSearch,
    title: 'AI screens each CV',
    who: 'auto',
    chips: [
      { label: 'Pass', tone: 'pass' },
      { label: 'Review: you decide', tone: 'review' },
      { label: 'Reject', tone: 'reject' },
    ],
  },
  {
    icon: Video,
    title: 'AI interview call',
    who: 'auto',
    chips: [
      { label: 'Link emailed to those who pass', tone: 'neutral' },
      { label: 'Remote video call', tone: 'neutral' },
      { label: 'Recorded', tone: 'neutral' },
    ],
  },
  {
    icon: UserCheck,
    title: 'Result to you',
    who: 'auto',
    chips: [
      { label: 'Pass: shortlisted', tone: 'pass' },
      { label: 'Unsure: you decide', tone: 'review' },
      { label: 'Fail: rejected', tone: 'reject' },
    ],
  },
];

const CHIP: Record<Tone, string> = {
  pass: 'border-pass-line bg-pass-tint text-pass',
  review: 'border-review-line bg-review-tint text-review',
  reject: 'border-reject-line bg-reject-tint text-reject',
  neutral: 'border-line bg-surface-muted text-ink-body',
};

/** Open until it is folded away; remembered per device, like the tour. */
const FOLDED_KEY = 'hr-mitra.how-it-works.folded';

function readFolded(): boolean {
  try {
    return window.localStorage.getItem(FOLDED_KEY) !== null;
  } catch {
    return false;
  }
}

function writeFolded(folded: boolean): void {
  try {
    if (folded) window.localStorage.setItem(FOLDED_KEY, '1');
    else window.localStorage.removeItem(FOLDED_KEY);
  } catch {
    // Not remembered on this device; it opens again next time.
  }
}

/**
 * "How HR Mitra works" on the overview: five steps as pictures, across on a
 * wide screen and down on a phone, each marked as the HR's or automatic.
 */
export function HowItWorks() {
  const [folded, setFolded] = useState(readFolded);
  const bodyId = useId();

  const toggle = () => {
    setFolded(!folded);
    writeFolded(!folded);
  };

  return (
    <Card className="overflow-hidden">
      <button
        type="button"
        onClick={toggle}
        aria-expanded={!folded}
        aria-controls={bodyId}
        className="flex w-full items-center justify-between gap-3 px-5 py-3.5 text-left hover:bg-surface-hover"
      >
        <span className="text-[14px] font-semibold text-ink">How HR Mitra works</span>
        <span className="flex items-center gap-1 text-[12px] text-ink-muted">
          {folded ? 'Show' : 'Hide'}
          <ChevronDown
            size={15}
            strokeWidth={2}
            className={cn('transition-transform', !folded && 'rotate-180')}
          />
        </span>
      </button>

      {!folded && (
        <ol
          id={bodyId}
          className="grid gap-0 border-t border-line-soft px-5 py-5 lg:grid-cols-5 lg:gap-3"
        >
          {STEPS.map((step, index) => (
            <StepItem
              key={step.title}
              step={step}
              number={index + 1}
              last={index === STEPS.length - 1}
            />
          ))}
        </ol>
      )}
    </Card>
  );
}

function StepItem({ step, number, last }: { step: Step; number: number; last: boolean }) {
  const Icon = step.icon;
  const auto = step.who === 'auto';

  return (
    <li className="relative flex gap-4 pb-6 last:pb-0 lg:flex-col lg:items-center lg:gap-3 lg:pb-0 lg:text-center">
      {/* The line joining one step to the next: down on a phone, across on a wide screen. */}
      {!last && (
        <>
          <span
            aria-hidden
            className="absolute top-12 bottom-0 left-[23px] w-px bg-primary-line lg:hidden"
          />
          <span
            aria-hidden
            className="absolute top-6 left-[calc(50%+32px)] hidden h-px w-[calc(100%-64px+12px)] bg-primary-line lg:block"
          />
        </>
      )}

      <div
        className={cn(
          'relative z-10 flex size-12 shrink-0 items-center justify-center rounded-full border',
          auto
            ? 'border-primary bg-primary text-white'
            : 'border-primary-line bg-primary-tint text-primary',
        )}
      >
        <Icon size={20} strokeWidth={1.9} />
        <span className="absolute -top-1 -right-1 flex size-5 items-center justify-center rounded-full border border-line bg-surface text-[11px] font-semibold text-ink">
          {number}
        </span>
      </div>

      <div className="min-w-0 lg:flex lg:flex-col lg:items-center">
        <p className="text-[14px] font-semibold text-ink">{step.title}</p>
        <p
          className={cn(
            'mt-0.5 text-[11px] font-semibold tracking-[0.6px] uppercase',
            auto ? 'text-primary' : 'text-ink-muted',
          )}
        >
          {auto ? 'Automatic' : 'You'}
        </p>
        <ul className="mt-2 flex flex-wrap gap-1.5 lg:justify-center">
          {step.chips.map((chip) => (
            <li
              key={chip.label}
              className={cn(
                'rounded-full border px-2 py-0.5 text-[11.5px] leading-[18px]',
                CHIP[chip.tone],
              )}
            >
              {chip.label}
            </li>
          ))}
        </ul>
      </div>
    </li>
  );
}
