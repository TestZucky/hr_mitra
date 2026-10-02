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
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useParams } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { CallTroubleButton } from '@/features/feedback/CallTroubleButton';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import type { PublicInterview, StartedInterview } from '@/types';
import { fetchPublicInterview, openInterviewCall, sendPhoto, startInterview } from './api';
import { clock } from './callRules';
import { deliverRecording } from './delivery';
import { forgetRecording, keptRecording, type Recording } from './keptRecording';
import { firstPhoto, openCamera, stopCamera, useCallPhotos } from './useCallPhotos';
import { KEPT_NOTE, useInterviewCall } from './useInterviewCall';

/**
 * The page an interview link opens (D21). Public: no account and no sign-in,
 * the token in the address is the candidate's only credential.
 *
 * Who the interview is for and with, then consent (an AI, recorded, ten
 * minutes at most), then the call with a countdown always on screen. The link
 * is used up only by a completed call: stopping for now, or a dropped line,
 * leaves it working, and starting again begins from the first question.
 */
const CAMERA_NEEDED =
  'The interview needs your camera. Allow it in your browser, then press Start again.';

export function InterviewPage() {
  const { token = '' } = useParams();
  const [view, setView] = useState<PublicInterview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [session, setSession] = useState<StartedInterview | null>(null);
  // The candidate's camera for the attempt under way, opened on Start.
  const [camera, setCamera] = useState<MediaStream | null>(null);
  const [starting, setStarting] = useState(false);
  // A finished call's recording this browser still holds: sent before
  // anything else, since the call is done and only the sending failed.
  const [kept, setKept] = useState<Recording | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchPublicInterview(token, controller.signal)
      .then(async (found) => {
        if (found.state === 'INVITED') {
          const recording = await keptRecording(token);
          if (controller.signal.aborted) return;
          setKept(recording);
        } else {
          // Completed, or the link no longer takes one: nothing left to send.
          void forgetRecording(token);
        }
        setView(found);
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setError(cause instanceof ApiError ? cause.message : 'Something went wrong.');
      });
    return () => controller.abort();
  }, [token]);

  // **No camera, no interview** (2026-09-29): the camera first, so turning it
  // down costs no attempt; then the attempt, and its first photo, which the
  // server needs before it opens the call.
  const start = useCallback(async () => {
    setStarting(true);
    setError(null);
    const opened = await openCamera();
    if (!opened) {
      setError(CAMERA_NEEDED);
      setStarting(false);
      return;
    }
    try {
      const started = await startInterview(token);
      const photo = await firstPhoto(opened);
      if (!photo) throw new Error('no picture');
      await sendPhoto(token, photo);
      setCamera(opened);
      setSession(started);
    } catch (cause) {
      stopCamera(opened);
      setError(cause instanceof ApiError ? cause.message : CAMERA_NEEDED);
    } finally {
      setStarting(false);
    }
  }, [token]);

  let body: ReactNode;
  if (session) {
    body = (
      <LiveCall
        key={session.attempt}
        session={session}
        token={token}
        firstName={view?.firstName ?? null}
        jobTitle={view?.jobTitle ?? ''}
        camera={camera}
        onRestart={() => {
          setSession(null);
          setCamera(null);
          void start();
        }}
      />
    );
  } else if (kept) {
    body = (
      <SendKept
        token={token}
        recording={kept}
        onGone={() => {
          // Refused for good: the link is the candidate's to start again.
          setKept(null);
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
  } else if (view.state === 'ROLE_FILLED') {
    body = (
      <Message
        icon={CircleCheck}
        title="This role has been filled"
        detail="The interview is no longer needed. Thank you for your interest."
      />
    );
  } else if (view.state === 'NO_LONGER_NEEDED') {
    body = (
      <Message
        icon={CircleCheck}
        title="This interview is no longer needed"
        detail="Thank you for your interest. The hiring team will be in touch if anything changes."
      />
    );
  } else if (view.state === 'PAUSED') {
    body = (
      <Message
        icon={PauseCircle}
        title="Hiring for this role is paused"
        detail="Please try this link again later. It works until the date in your email."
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
    body = <Welcome view={view} starting={starting} error={error} onStart={() => void start()} />;
  }

  return (
    // In a call the page becomes the call, dark and wide, like a meeting,
    // and goes back to the plain card for everything else.
    session ? (
      <div className="fixed inset-0 overflow-y-auto bg-[#202124]">{body}</div>
    ) : (
      <div className="flex min-h-dvh flex-col items-center bg-canvas px-4 py-8 sm:py-14">
        <BrandMark className="mb-8" />
        <div className="w-full max-w-[520px]">{body}</div>
        <div className="mt-6 flex flex-wrap items-center justify-center gap-x-5 gap-y-1">
          <CallTroubleButton token={token} />
          <Link
            to={paths.privacy}
            className="text-[13px] text-ink-muted underline-offset-2 hover:text-ink hover:underline"
          >
            Privacy
          </Link>
        </div>
      </div>
    )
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
          <strong className="font-medium">{minutes} minutes</strong> at most, so keep your answers
          short and to the point.
        </li>
        <li>• Find a quiet place. Headphones help.</li>
        <li>
          • You can stop and come back to this link later; it starts again from the beginning.
        </li>
        <li>
          • Keep to the interview: the assistant only talks about this role. Off-topic requests get
          a warning, and after three the call ends.
        </li>
        <li>
          • <strong className="font-medium">Your camera is needed.</strong> It takes 3 photos during
          the call so the hiring team can see who they spoke to.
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
          I confirm I am{' '}
          <strong className="font-medium text-ink">
            {view.firstName ?? 'the person this interview was sent to'}
          </strong>
          . I understand the interview is held by an AI and is{' '}
          <strong className="font-medium text-ink">recorded</strong>, with photos from my camera, so
          the hiring team can see and listen to it, and I agree.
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

/** Sends the recording of a finished call that this browser kept when it
 * could not be sent. */
function SendKept({
  token,
  recording,
  onGone,
}: {
  token: string;
  recording: Recording;
  onGone: () => void;
}) {
  const [phase, setPhase] = useState<'sending' | 'done' | 'failed'>('sending');
  const send = useCallback(() => {
    deliverRecording(token, recording)
      .then(() => setPhase('done'))
      .catch((cause: unknown) => {
        if (cause instanceof ApiError && !cause.isNetworkFailure && cause.status < 500) {
          // Refused for good, and forgotten: say so on the page behind.
          onGone();
          return;
        }
        setPhase('failed');
      });
  }, [token, recording, onGone]);
  // Once, on arrival: a second send in development's double mount would only
  // be answered "already completed", but it is two uploads of the same call.
  const sent = useRef(false);
  useEffect(() => {
    if (sent.current) return;
    sent.current = true;
    send();
  }, [send]);
  const again = () => {
    setPhase('sending');
    send();
  };

  if (phase === 'done') {
    return (
      <Message
        icon={CircleCheck}
        title="Thank you, your interview is complete"
        detail="The hiring team will be in touch."
      />
    );
  }
  if (phase === 'failed') {
    return (
      <Message
        icon={TriangleAlert}
        title="Your interview was not sent yet"
        detail={KEPT_NOTE}
        action={<Button onClick={again}>Try again</Button>}
      />
    );
  }
  return <Message icon={Loader} spin title="Sending your interview…" />;
}

function LiveCall({
  session,
  token,
  firstName,
  jobTitle,
  camera,
  onRestart,
}: {
  session: StartedInterview;
  token: string;
  firstName: string | null;
  jobTitle: string;
  camera: MediaStream | null;
  onRestart: () => void;
}) {
  const send = useCallback((recording: Recording) => deliverRecording(token, recording), [token]);
  const openCall = useCallback(
    (sdp: string) => openInterviewCall(token, sdp).then((opened) => opened.answerSdp),
    [token],
  );
  const { state, toggleMute, leave, resend } = useInterviewCall(session, send, openCall);
  const photo = useCallback((image: Blob) => sendPhoto(token, image), [token]);
  useCallPhotos(state.phase, camera, photo);

  if (state.phase === 'done') {
    return (
      <Centered>
        <Message
          icon={CircleCheck}
          title="Thank you, your interview is complete"
          detail="The hiring team will be in touch."
        />
      </Centered>
    );
  }
  if (state.phase === 'paused') {
    return (
      <Centered>
        <Message
          icon={PauseCircle}
          title={state.error ? 'The call stopped' : 'You left the call'}
          detail={
            state.error ??
            'Nothing was saved. You can start again whenever you are ready, from this same link.'
          }
          action={<Button onClick={onRestart}>Start again</Button>}
        />
      </Centered>
    );
  }
  if (state.phase === 'failed') {
    return (
      <Centered>
        <Message
          icon={TriangleAlert}
          title="Your interview was not sent yet"
          detail={state.error}
          action={<Button onClick={resend}>Try again</Button>}
        />
      </Centered>
    );
  }
  if (state.phase === 'sending' || state.phase === 'closing') {
    return (
      <Centered>
        <Message icon={Loader} spin title="Saving your interview…" />
      </Centered>
    );
  }

  const live = state.phase === 'live';
  return (
    <CallStage
      live={live}
      secondsLeft={state.secondsLeft}
      jobTitle={jobTitle}
      speaking={state.speaking}
      muted={state.muted || state.awaitingGreeting}
      awaitingGreeting={state.awaitingGreeting}
      you={firstName}
      question={state.question}
      camera={camera}
      onToggleMute={toggleMute}
      onLeave={leave}
    />
  );
}

/**
 * The call, as a meeting screen: who is on it, who is speaking, that it is
 * being recorded and how long is left, and the two things a person does on a
 * call, mute, and leave. The question is shown as a caption, so a candidate
 * who missed a word can still read it.
 */
function CallStage({
  live,
  secondsLeft,
  jobTitle,
  speaking,
  muted,
  awaitingGreeting,
  you,
  question,
  camera,
  onToggleMute,
  onLeave,
}: {
  live: boolean;
  secondsLeft: number;
  jobTitle: string;
  speaking: 'agent' | 'candidate' | null;
  muted: boolean;
  /** The microphone is off until Maya has said hello. */
  awaitingGreeting: boolean;
  you: string | null;
  question: { number: number; of: number; text: string } | null;
  /** The candidate's own camera, shown to them. */
  camera: MediaStream | null;
  onToggleMute: () => void;
  onLeave: () => void;
}) {
  const low = secondsLeft <= 30;
  return (
    <div className="flex min-h-dvh flex-col text-white">
      <div className="flex items-center justify-between gap-3 px-4 py-3 text-[13px] sm:px-6">
        <span className="flex items-center gap-2 rounded-full bg-white/10 px-3 py-1.5 font-medium">
          <span aria-hidden className="size-2.5 animate-pulse rounded-full bg-[#ea4335]" />
          Recording
        </span>
        <span className="hidden truncate text-white/70 sm:block">{jobTitle} interview</span>
        <span
          role="timer"
          aria-label="Time left"
          className={cn(
            'rounded-full bg-white/10 px-3 py-1.5 font-medium tabular-nums',
            low ? 'text-[#f28b82]' : 'text-white/90',
          )}
        >
          {clock(secondsLeft)} left
        </span>
      </div>

      <div className="flex flex-1 items-center justify-center px-3 sm:px-6">
        <div className="grid w-full max-w-[1200px] gap-3 sm:grid-cols-2 sm:gap-4">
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
            camera={camera}
            tone="bg-[#81c995] text-[#0d652d]"
          />
        </div>
      </div>

      <div aria-live="polite" className="min-h-[76px] px-4 pt-4 text-center">
        {!live ? (
          <p className="flex items-center justify-center gap-2 text-[15px] text-white/80">
            <Loader size={15} className="animate-spin" /> Connecting…
          </p>
        ) : question ? (
          <>
            <div className="text-[11px] font-semibold tracking-[0.4px] text-white/50 uppercase">
              Question {question.number} of {question.of}
            </div>
            <p className="mx-auto mt-1 max-w-[640px] text-[16px] leading-[1.5] text-white">
              {question.text}
            </p>
          </>
        ) : awaitingGreeting ? (
          <p className="text-[15px] text-white/70">
            Your microphone turns on once Maya has said hello.
          </p>
        ) : (
          <p className="text-[15px] text-white/70">
            {speaking === 'agent' ? 'Maya is speaking…' : 'Speak whenever you are ready.'}
          </p>
        )}
      </div>

      <div className="flex items-center justify-center gap-4 px-4 pt-3 pb-3">
        <button
          type="button"
          onClick={onToggleMute}
          disabled={!live || awaitingGreeting}
          aria-pressed={muted}
          aria-label={muted ? 'Unmute microphone' : 'Mute microphone'}
          className={cn(
            'flex size-14 items-center justify-center rounded-full transition-colors disabled:opacity-40',
            muted ? 'bg-[#ea4335] hover:bg-[#d93025]' : 'bg-[#3c4043] hover:bg-[#4a4e51]',
          )}
        >
          {muted ? <MicOff size={22} /> : <Mic size={22} />}
        </button>
        <button
          type="button"
          onClick={onLeave}
          aria-label="Leave the call"
          className="flex h-14 items-center gap-2 rounded-full bg-[#ea4335] px-7 font-medium transition-colors hover:bg-[#d93025]"
        >
          <PhoneOff size={22} />
          <span className="text-[15px]">Leave</span>
        </button>
      </div>
      <p className="pb-4 text-center text-[11px] text-white/50">
        Speak any time. Maya stops when you talk. Leaving keeps your link working.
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
  camera = null,
  tone,
}: {
  name: string;
  label: string;
  initial: string;
  speaking: boolean;
  muted?: boolean;
  camera?: MediaStream | null;
  tone: string;
}) {
  return (
    <div className="relative flex aspect-[4/3] items-center justify-center overflow-hidden rounded-2xl bg-[#3c4043] pb-8 sm:aspect-video">
      {camera && <SelfView stream={camera} />}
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

/** The candidate's own camera, mirrored as a mirror is, over their tile. */
function SelfView({ stream }: { stream: MediaStream }) {
  const video = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    if (video.current) video.current.srcObject = stream;
  }, [stream]);
  return (
    <video
      ref={video}
      autoPlay
      muted
      playsInline
      aria-label="Your camera"
      className="absolute inset-0 size-full -scale-x-100 object-cover"
    />
  );
}

/** A message on the call's dark screen: centred, like one in a meeting app. */
function Centered({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh items-center justify-center p-4">
      <div className="w-full max-w-[520px]">{children}</div>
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
