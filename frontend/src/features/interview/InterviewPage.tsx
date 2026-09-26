import {
  CircleCheck,
  Clock,
  Loader,
  Mic,
  MicOff,
  PauseCircle,
  PhoneOff,
  TriangleAlert,
} from 'lucide-react';
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { useParams } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import type { PublicInterview, StartedInterview } from '@/types';
import { fetchPublicInterview, sendRecording, startInterview } from './api';
import { clock } from './callRules';
import { useInterviewCall } from './useInterviewCall';

/**
 * The page an interview link opens (D21). Public: no account and no sign-in —
 * the token in the address is the candidate's only credential.
 *
 * Who the interview is for and with, then consent (an AI, recorded, five
 * minutes at most), then the call with a countdown always on screen. The link
 * is used up only by a completed call: stopping for now, or a dropped line,
 * leaves it working, and starting again begins from the first question.
 */
export function InterviewPage() {
  const { token = '' } = useParams();
  const [view, setView] = useState<PublicInterview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [session, setSession] = useState<StartedInterview | null>(null);
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetchPublicInterview(token, controller.signal)
      .then(setView)
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setError(cause instanceof ApiError ? cause.message : 'Something went wrong.');
      });
    return () => controller.abort();
  }, [token]);

  const start = useCallback(() => {
    setStarting(true);
    setError(null);
    startInterview(token)
      .then(setSession)
      .catch((cause: unknown) =>
        setError(cause instanceof ApiError ? cause.message : 'Something went wrong.'),
      )
      .finally(() => setStarting(false));
  }, [token]);

  let body: ReactNode;
  if (session) {
    body = (
      <LiveCall
        key={session.clientSecret}
        session={session}
        token={token}
        firstName={view?.firstName ?? null}
        jobTitle={view?.jobTitle ?? ''}
        onRestart={() => {
          setSession(null);
          start();
        }}
      />
    );
  } else if (view === null && error === null) {
    body = <Message icon={Loader} spin title="Opening your interview…" />;
  } else if (view === null) {
    body = <Message icon={TriangleAlert} title="This link does not work" detail={error} />;
  } else if (view.state === 'COMPLETED') {
    body = (
      <Message
        icon={CircleCheck}
        title="You have completed this interview"
        detail="Thank you. The hiring team will be in touch."
      />
    );
  } else if (view.state === 'EXPIRED') {
    body = (
      <Message
        icon={Clock}
        title="This link has expired"
        detail="Please contact the hiring team if you would still like to be interviewed."
      />
    );
  } else if (view.state === 'CANCELLED') {
    body = (
      <Message
        icon={TriangleAlert}
        title="This link was replaced"
        detail="A newer interview link was sent to you. Please use the latest email."
      />
    );
  } else {
    body = <Welcome view={view} starting={starting} error={error} onStart={start} />;
  }

  return (
    // In a call the page becomes the call — dark and wide, like a meeting —
    // and goes back to the plain card for everything else.
    <div
      className={cn(
        'flex min-h-dvh flex-col items-center px-4 py-8 sm:py-10',
        session ? 'bg-[#131314]' : 'bg-canvas',
      )}
    >
      {!session && <BrandMark className="mb-8" />}
      <div className={cn('w-full', session ? 'max-w-[880px]' : 'max-w-[520px]')}>{body}</div>
    </div>
  );
}

function Welcome({
  view,
  starting,
  error,
  onStart,
}: {
  view: PublicInterview;
  starting: boolean;
  error: string | null;
  onStart: () => void;
}) {
  const [agreed, setAgreed] = useState(false);
  const minutes = Math.round(view.maxSeconds / 60);

  return (
    <Card className="p-6 sm:p-8">
      <h1 className="text-[20px] font-semibold text-ink">
        Hi{view.firstName ? ` ${view.firstName}` : ''}, welcome to your interview
      </h1>
      <p className="mt-2 text-[14px] leading-[1.6] text-ink-muted">
        For <strong className="font-medium text-ink">{view.jobTitle}</strong>
        {view.company ? ` at ${view.company}` : ''}.
      </p>
      <ul className="mt-5 space-y-2 text-[14px] leading-[1.6] text-ink">
        <li>
          • You will talk to an <strong className="font-medium">AI assistant</strong>, out loud.
        </li>
        <li>
          • {view.questionCount} short questions,{' '}
          <strong className="font-medium">{minutes} minutes</strong> at most.
        </li>
        <li>• Find a quiet place. Headphones help.</li>
        <li>
          • You can stop and come back to this link later; it starts again from the beginning.
        </li>
      </ul>
      <label className="mt-6 flex items-start gap-2.5 text-[13px] leading-[1.6] text-ink-muted">
        <input
          type="checkbox"
          checked={agreed}
          onChange={(event) => setAgreed(event.target.checked)}
          className="mt-1"
        />
        <span>
          I understand the interview is held by an AI and is{' '}
          <strong className="font-medium text-ink">recorded</strong> so the hiring team can listen
          to it, and I agree.
        </span>
      </label>
      <Button className="mt-5" fullWidth onClick={onStart} disabled={!agreed || starting}>
        {starting ? <Loader size={14} className="animate-spin" /> : <Mic size={14} />}
        Start interview
      </Button>
      {error && (
        <p role="alert" className="mt-3 text-[13px] text-reject">
          {error}
        </p>
      )}
    </Card>
  );
}

function LiveCall({
  session,
  token,
  firstName,
  jobTitle,
  onRestart,
}: {
  session: StartedInterview;
  token: string;
  firstName: string | null;
  jobTitle: string;
  onRestart: () => void;
}) {
  const send = useCallback(
    (recording: { call: Blob; microphone: Blob; questionMarks: number[] }) =>
      sendRecording(token, recording),
    [token],
  );
  const { state, toggleMute, leave, resend } = useInterviewCall(session, send);

  if (state.phase === 'done') {
    return (
      <Message
        icon={CircleCheck}
        title="Thank you — your interview is complete"
        detail="The hiring team will be in touch."
      />
    );
  }
  if (state.phase === 'paused') {
    return (
      <Message
        icon={PauseCircle}
        title={state.error ? 'The call stopped' : 'You left the call'}
        detail={
          state.error ??
          'Nothing was saved. You can start again whenever you are ready, from this same link.'
        }
        action={<Button onClick={onRestart}>Start again</Button>}
      />
    );
  }
  if (state.phase === 'failed') {
    return (
      <Message
        icon={TriangleAlert}
        title="Your interview was not saved yet"
        detail={state.error}
        action={<Button onClick={resend}>Try again</Button>}
      />
    );
  }
  if (state.phase === 'sending' || state.phase === 'closing') {
    return <Message icon={Loader} spin title="Saving your interview…" />;
  }

  const live = state.phase === 'live';
  return (
    <CallStage
      live={live}
      secondsLeft={state.secondsLeft}
      jobTitle={jobTitle}
      speaking={state.speaking}
      muted={state.muted}
      you={firstName}
      question={state.question}
      onToggleMute={toggleMute}
      onLeave={leave}
    />
  );
}

/**
 * The call, as a meeting screen: who is on it, who is speaking, that it is
 * being recorded and how long is left, and the two things a person does on a
 * call — mute, and leave. The question is shown as a caption, so a candidate
 * who missed a word can still read it.
 */
function CallStage({
  live,
  secondsLeft,
  jobTitle,
  speaking,
  muted,
  you,
  question,
  onToggleMute,
  onLeave,
}: {
  live: boolean;
  secondsLeft: number;
  jobTitle: string;
  speaking: 'agent' | 'candidate' | null;
  muted: boolean;
  you: string | null;
  question: { number: number; of: number; text: string } | null;
  onToggleMute: () => void;
  onLeave: () => void;
}) {
  const low = secondsLeft <= 30;
  return (
    <div className="overflow-hidden rounded-2xl bg-[#202124] text-white">
      <div className="flex items-center justify-between gap-3 px-4 py-3 text-[13px]">
        <span className="flex items-center gap-2 rounded-full bg-white/10 px-2.5 py-1 font-medium">
          <span aria-hidden className="size-2 animate-pulse rounded-full bg-[#ea4335]" />
          Recording
        </span>
        <span className="truncate text-white/70">{jobTitle} interview</span>
        <span
          role="timer"
          aria-label="Time left"
          className={cn('font-medium tabular-nums', low ? 'text-[#f28b82]' : 'text-white/90')}
        >
          {clock(secondsLeft)} left
        </span>
      </div>

      <div className="grid gap-3 px-3 pt-1 sm:grid-cols-2">
        <Tile
          name="Maya"
          label="AI interviewer"
          initial="M"
          speaking={speaking === 'agent'}
          tone="bg-[#8ab4f8] text-[#174ea6]"
        />
        <Tile
          name="You"
          label={you ?? 'Candidate'}
          initial={(you ?? 'Y').charAt(0).toUpperCase()}
          speaking={speaking === 'candidate' && !muted}
          muted={muted}
          tone="bg-[#81c995] text-[#0d652d]"
        />
      </div>

      <div aria-live="polite" className="min-h-[72px] px-4 pt-4 text-center">
        {!live ? (
          <p className="flex items-center justify-center gap-2 text-[14px] text-white/80">
            <Loader size={14} className="animate-spin" /> Connecting…
          </p>
        ) : question ? (
          <>
            <div className="text-[11px] font-semibold tracking-[0.4px] text-white/50 uppercase">
              Question {question.number} of {question.of}
            </div>
            <p className="mx-auto mt-1 max-w-[440px] text-[15px] leading-[1.5] text-white">
              {question.text}
            </p>
          </>
        ) : (
          <p className="text-[14px] text-white/70">
            {speaking === 'agent' ? 'Maya is speaking…' : 'Speak whenever you are ready.'}
          </p>
        )}
      </div>

      <div className="flex items-center justify-center gap-4 px-4 pt-3 pb-5">
        <button
          type="button"
          onClick={onToggleMute}
          disabled={!live}
          aria-pressed={muted}
          aria-label={muted ? 'Unmute microphone' : 'Mute microphone'}
          className={cn(
            'flex size-12 items-center justify-center rounded-full transition-colors disabled:opacity-40',
            muted ? 'bg-[#ea4335] hover:bg-[#d93025]' : 'bg-[#3c4043] hover:bg-[#4a4e51]',
          )}
        >
          {muted ? <MicOff size={20} /> : <Mic size={20} />}
        </button>
        <button
          type="button"
          onClick={onLeave}
          aria-label="Leave the call"
          className="flex h-12 items-center gap-2 rounded-full bg-[#ea4335] px-6 font-medium transition-colors hover:bg-[#d93025]"
        >
          <PhoneOff size={20} />
          <span className="text-[14px]">Leave</span>
        </button>
      </div>
      <p className="pb-4 text-center text-[11px] text-white/50">
        Leaving before the end keeps your link working — you can start again later.
      </p>
    </div>
  );
}

function Tile({
  name,
  label,
  initial,
  speaking,
  muted = false,
  tone,
}: {
  name: string;
  label: string;
  initial: string;
  speaking: boolean;
  muted?: boolean;
  tone: string;
}) {
  return (
    <div className="relative flex aspect-[4/3] items-center justify-center rounded-xl bg-[#3c4043] pb-8 sm:aspect-video">
      <span
        aria-hidden
        className={cn(
          'flex size-20 items-center justify-center rounded-full text-[32px] font-medium transition-shadow sm:size-28 sm:text-[40px]',
          tone,
          speaking && 'ring-4 ring-[#8ab4f8]/80 ring-offset-4 ring-offset-[#3c4043]',
        )}
      >
        {initial}
      </span>
      <div className="absolute bottom-3 left-3 flex items-center gap-1.5 rounded-md bg-black/30 px-2 py-0.5 text-[13px]">
        <span className="font-medium">{name}</span>
        <span className="text-white/60">· {label}</span>
      </div>
      {muted && (
        <span
          aria-label="Muted"
          className="absolute top-2 right-2 flex size-7 items-center justify-center rounded-full bg-black/40"
        >
          <MicOff size={14} />
        </span>
      )}
      {speaking && <span className="sr-only">{name} is speaking</span>}
    </div>
  );
}

function Message({
  icon: Icon,
  title,
  detail,
  action,
  spin = false,
}: {
  icon: typeof CircleCheck;
  title: string;
  detail?: string | null;
  action?: ReactNode;
  spin?: boolean;
}) {
  return (
    <Card className="p-8 text-center">
      <Icon
        size={28}
        strokeWidth={1.75}
        aria-hidden
        className={cn('mx-auto mb-3 text-primary', spin && 'animate-spin')}
      />
      <h1 className="text-[17px] font-semibold text-ink">{title}</h1>
      {detail && <p className="mt-2 text-[14px] leading-[1.6] text-ink-muted">{detail}</p>}
      {action && <div className="mt-5">{action}</div>}
    </Card>
  );
}
