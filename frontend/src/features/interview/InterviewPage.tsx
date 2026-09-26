import { CircleCheck, Clock, Loader, Mic, PauseCircle, TriangleAlert } from 'lucide-react';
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
    <div className="flex min-h-dvh flex-col items-center bg-canvas px-4 py-8 sm:py-14">
      <BrandMark className="mb-8" />
      <div className="w-full max-w-[520px]">{body}</div>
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
  onRestart,
}: {
  session: StartedInterview;
  token: string;
  onRestart: () => void;
}) {
  const send = useCallback(
    (recording: { call: Blob; microphone: Blob; questionMarks: number[] }) =>
      sendRecording(token, recording),
    [token],
  );
  const { state, pause, resend } = useInterviewCall(session, send);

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
        title="Stopped for now"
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
  const low = state.secondsLeft <= 30;
  return (
    <Card className="p-6 text-center sm:p-8">
      <div
        role="timer"
        aria-label="Time left"
        className={cn('text-[40px] font-semibold tabular-nums', low ? 'text-reject' : 'text-ink')}
      >
        {clock(state.secondsLeft)}
      </div>
      <div className="mt-1 text-[12px] text-ink-subtle">time left</div>

      <div
        aria-live="polite"
        className={cn(
          'mx-auto mt-6 flex size-24 items-center justify-center rounded-full transition-colors',
          state.speaking === 'agent'
            ? 'bg-primary-soft text-primary'
            : state.speaking === 'candidate'
              ? 'bg-pass-tint text-pass'
              : 'bg-surface-muted text-ink-subtle',
        )}
      >
        {live ? (
          <Mic size={32} strokeWidth={1.75} />
        ) : (
          <Loader size={28} className="animate-spin" />
        )}
      </div>
      <p className="mt-3 text-[13px] text-ink-muted">
        {!live
          ? 'Connecting…'
          : state.speaking === 'agent'
            ? 'The assistant is speaking…'
            : state.speaking === 'candidate'
              ? 'Listening…'
              : 'Your turn — speak whenever you are ready.'}
      </p>

      {state.question && (
        <div className="mt-6 rounded-control border border-line bg-surface-muted p-4 text-left">
          <div className="text-[11px] font-semibold tracking-[0.4px] text-ink-subtle uppercase">
            Question {state.question.number} of {state.question.of}
          </div>
          <p className="mt-1 text-[14px] leading-[1.6] text-ink">{state.question.text}</p>
        </div>
      )}

      <Button variant="ghost" className="mt-6" onClick={pause} disabled={!live}>
        <PauseCircle size={14} /> Not a good time — stop for now
      </Button>
    </Card>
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
