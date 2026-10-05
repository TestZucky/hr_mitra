import {
  BriefcaseBusiness,
  Flag,
  PhoneCall,
  Sparkles,
  UploadCloud,
  type LucideIcon,
} from 'lucide-react';
import { useEffect, useId, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import { hasSeenTutorial, markTutorialSeen, onOpenTutorial } from './tutorialStorage';

interface Step {
  icon: LucideIcon;
  title: string;
  body: string;
}

/** The whole product in five cards. Short on purpose: it is read once, by
 * somebody who wants to get to work. */
const STEPS: Step[] = [
  {
    icon: Sparkles,
    title: 'Welcome to HR Mitra',
    body: 'Your hiring assistant. It reads every CV against the job, screens candidates for you and even holds the first phone round. Here is how it works, in four steps.',
  },
  {
    icon: BriefcaseBusiness,
    title: '1. Create an opening',
    body: 'Upload the job description, or type a few lines about the role. The AI fills in the opening and pulls out what the role needs. Check both, fix anything it got wrong, then publish.',
  },
  {
    icon: UploadCloud,
    title: '2. Add CVs',
    body: 'Drop in up to 100 CVs at once, PDF or Word. Each one is screened against the job and marked Pass, Review or Reject, against a pass bar you set.',
  },
  {
    icon: PhoneCall,
    title: '3. AI phone round',
    body: 'Candidates who pass get a link to a 10 minute AI voice interview. You get the recording, the answers and a result, without making the calls.',
  },
  {
    icon: Flag,
    title: '4. You decide',
    body: 'The AI recommends, you make the call. If anything it produced looks wrong, press Report on it. Every report is read by a person.',
  },
];

/**
 * The first-run tour, shown once per device when somebody arrives in the app,
 * and again from "Take the tour" in the account menu.
 *
 * Mounted once in the shell. Skipping counts as seen: a tour that comes back
 * after "Skip" is a tour people learn to hate.
 */
export function Tutorial() {
  const [open, setOpen] = useState(() => !hasSeenTutorial());
  const [step, setStep] = useState(0);
  const navigate = useNavigate();
  const titleId = useId();
  const forward = useRef<HTMLButtonElement>(null);

  useEffect(
    () =>
      onOpenTutorial(() => {
        setStep(0);
        setOpen(true);
      }),
    [],
  );

  // On the button that moves forward, not the first one in the dialog (Skip),
  // so Enter walks through the tour. Again on each step, because the last
  // step's button is a different element.
  useEffect(() => {
    if (open) forward.current?.focus();
  }, [open, step]);

  const close = () => {
    markTutorialSeen();
    setOpen(false);
  };

  const finish = () => {
    close();
    navigate(paths.jobs);
  };

  if (!open) return null;

  const current = STEPS[step];
  const last = step === STEPS.length - 1;
  const Icon = current.icon;

  return (
    <Dialog
      open
      onClose={close}
      aria-labelledby={titleId}
      className="top-1/2 left-1/2 w-[min(440px,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 overflow-hidden rounded-lg border border-line/70 bg-surface p-0 shadow-lg"
    >
      <div className="flex h-32 items-center justify-center bg-primary-tint">
        <span
          key={step}
          className="flex size-16 items-center justify-center rounded-2xl bg-surface text-primary shadow-sm motion-safe:animate-lift-in"
        >
          <Icon size={30} strokeWidth={1.6} aria-hidden />
        </span>
      </div>

      <div className="px-6 pt-5 pb-6">
        <p className="text-[12px] font-medium text-ink-subtle" aria-live="polite">
          Step {step + 1} of {STEPS.length}
        </p>
        <h2 id={titleId} className="mt-1 text-[18px] font-semibold tracking-[-0.3px] text-ink">
          {current.title}
        </h2>
        <p className="mt-2 min-h-[4.5rem] text-[14px] leading-[1.65] text-ink-muted">
          {current.body}
        </p>

        <div className="mt-5 flex justify-center gap-1.5" aria-hidden>
          {STEPS.map((_, index) => (
            <span
              key={index}
              className={cn(
                'h-1.5 rounded-full transition-[width,background-color] duration-200',
                index === step ? 'w-5 bg-primary' : 'w-1.5 bg-line-strong',
              )}
            />
          ))}
        </div>

        <div className="mt-6 flex items-center justify-between gap-2">
          <Button variant="quiet" onClick={close}>
            Skip
          </Button>
          <div className="flex gap-2">
            {step > 0 && (
              <Button variant="ghost" onClick={() => setStep(step - 1)}>
                Back
              </Button>
            )}
            {last ? (
              <Button ref={forward} onClick={finish}>
                Get started
              </Button>
            ) : (
              <Button ref={forward} onClick={() => setStep(step + 1)}>
                Next
              </Button>
            )}
          </div>
        </div>
      </div>
    </Dialog>
  );
}
