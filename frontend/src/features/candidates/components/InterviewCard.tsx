import { Loader, Mail, Play, RefreshCw } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { ReportButton } from '@/features/feedback/ReportButton';
import { waitFor } from '@/features/auth/waitFor';
import { ApiError, ErrorCode } from '@/lib/api';
import { cn } from '@/lib/cn';
import { PaidPlanLink } from '@/features/plan/PaidPlanLink';
import { usedUp } from '@/features/plan/useFreePlan';
import type { Interview, Allowance, InterviewAnswer } from '@/types';
import { interviewRecordingUrl, resendInterview } from '../api';
import { InterviewPhotos } from './InterviewPhotos';
import { RESULT } from '../interviewResult';
import type { InterviewState } from '../useInterview';

/**
 * The telephonic round on the candidate page (D21): where the link is, and
 * once the call is scored, what came of it, the recording, each question
 * with what the candidate said and how it was marked, and the summary.
 *
 * **What was said is our transcription of the candidate's own voice**, never
 * text their browser sent; a mark's quote is always words from the answer.
 */

const DATE = new Intl.DateTimeFormat(undefined, {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

/** `state` is the page's, shared with the decision buttons, which wait for
 * the result this card shows. `allowance`, the free plan's AI phone screens,
 * says why there is no link when that is the reason. `canSend`, the candidate
 * is in the telephonic round with an email address, is when a candidate with
 * no link can be sent one from here: the one the free plan could not cover
 * when they passed, once there are calls again. `onSent` follows every link
 * sent from here, which may have spent one. */
export function InterviewCard({
  applicationId,
  state,
  allowance = null,
  canSend = false,
  onSent,
}: {
  applicationId: string;
  state: InterviewState;
  allowance?: Allowance | null;
  canSend?: boolean;
  onSent?: () => void;
}) {
  const { interview, status, error, refresh, apply } = state;
  const sent = (link: Interview) => {
    apply(link);
    onSent?.();
  };

  return (
    <Card className="mb-4 p-4 sm:p-6">
      <div className="mb-3 flex items-center gap-2">
        <h2 className="text-[14px] font-semibold text-ink">Telephonic round</h2>
        <span className="text-[12px] text-ink-subtle">AI voice interview</span>
        {interview && (
          <ReportButton topic="INTERVIEW" subjectId={applicationId} className="-my-1 ml-auto" />
        )}
      </div>
      {status === 'loading' && <p className="text-[13px] text-ink-muted">Loading…</p>}
      {status === 'error' && (
        <p className="text-[13px] text-reject">
          {error?.message ?? 'Could not load the interview.'}{' '}
          <button type="button" className="underline" onClick={refresh}>
            Try again
          </button>
        </p>
      )}
      {status === 'ready' && interview === null && usedUp(allowance) && (
        <p className="text-[13px] text-ink-muted">
          No AI interview link was sent: you have used all {allowance?.allowance} free AI phone
          screens. Call the candidate yourself, then move them on or reject them. Want more?{' '}
          <PaidPlanLink />.
        </p>
      )}
      {status === 'ready' && interview === null && !usedUp(allowance) && canSend && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-[13px] leading-[1.6] text-ink-muted">
            No AI interview link has been sent. Send one and the candidate is emailed a link to the
            AI voice interview, or call them yourself.
          </p>
          <ResendButton
            applicationId={applicationId}
            onResent={sent}
            fresh
            label="Send AI interview link"
          />
        </div>
      )}
      {status === 'ready' && interview === null && !usedUp(allowance) && !canSend && (
        <p className="text-[13px] text-ink-muted">
          No AI interview link has been sent. One goes out when a candidate reaches the telephonic
          round, if they have an email address and your free AI phone screens are not used up (5 on
          the free plan). Until then, call the candidate yourself, then move them on or reject them.
        </p>
      )}
      {status === 'ready' && interview !== null && (
        <InterviewBody
          applicationId={applicationId}
          interview={interview}
          onResent={sent}
          onRefresh={refresh}
        />
      )}
    </Card>
  );
}

function InterviewBody({
  applicationId,
  interview,
  onResent,
  onRefresh,
}: {
  applicationId: string;
  interview: Interview;
  onResent: (interview: Interview) => void;
  onRefresh: () => void;
}) {
  if (interview.status === 'COMPLETED' && interview.result === null) {
    return (
      <p className="flex items-center gap-2 text-[13px] text-ink-muted">
        <Loader size={14} className="animate-spin" /> Completed
        {interview.completedAt ? ` on ${DATE.format(new Date(interview.completedAt))}` : ''}, being
        scored.{' '}
        <button type="button" className="underline" onClick={onRefresh}>
          Refresh
        </button>
      </p>
    );
  }
  if (interview.status === 'COMPLETED') {
    return <Scored applicationId={applicationId} interview={interview} />;
  }

  const expired = interview.status === 'EXPIRED' || interview.status === 'CANCELLED';
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <p className="text-[13px] leading-[1.6] text-ink-muted">
        {expired
          ? 'The link expired before the candidate completed the interview.'
          : interview.emailSentAt
            ? `Link emailed ${DATE.format(new Date(interview.emailSentAt))}, valid until ${DATE.format(new Date(interview.expiresAt))}.`
            : 'The interview email could not be sent.'}
        {!expired &&
          interview.attempts > 0 &&
          ` Started ${interview.attempts} time(s), not finished yet.`}
      </p>
      <ResendButton applicationId={applicationId} onResent={onResent} fresh={expired} />
    </div>
  );
}

function ResendButton({
  applicationId,
  onResent,
  fresh,
  label,
}: {
  applicationId: string;
  onResent: (interview: Interview) => void;
  fresh: boolean;
  label?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Past the hourly resend limit (20 an hour): said next to the button and the
  // button held off until the server would take it, rather than a popup or a
  // button that refuses again on every click (2026-10-01).
  const [waitSeconds, setWaitSeconds] = useState<number | null>(null);

  useEffect(() => {
    if (waitSeconds === null) return;
    const timer = setTimeout(() => {
      setWaitSeconds(null);
      setError(null);
    }, waitSeconds * 1000);
    return () => clearTimeout(timer);
  }, [waitSeconds]);

  return (
    <div className="flex flex-col items-end gap-1">
      <Button
        variant="ghost"
        size="sm"
        disabled={busy || waitSeconds !== null}
        onClick={() => {
          setBusy(true);
          setError(null);
          resendInterview(applicationId)
            .then(onResent)
            .catch((cause: unknown) => {
              if (
                cause instanceof ApiError &&
                cause.code === ErrorCode.tooManyRequests &&
                cause.retryAfterSeconds !== undefined
              ) {
                setWaitSeconds(cause.retryAfterSeconds);
                setError(
                  `You have sent a lot of links in the last hour. You can send another in ${waitFor(cause.retryAfterSeconds)}.`,
                );
                return;
              }
              setError(cause instanceof ApiError ? cause.message : 'Something went wrong.');
            })
            .finally(() => setBusy(false));
        }}
      >
        {fresh ? <Mail size={13} /> : <RefreshCw size={13} />}
        {label ?? (fresh ? 'Send a new link' : 'Resend link')}
      </Button>
      {error && (
        <p role="alert" className="text-[12px] text-reject">
          {error}
        </p>
      )}
    </div>
  );
}

function Scored({ applicationId, interview }: { applicationId: string; interview: Interview }) {
  const audio = useRef<HTMLAudioElement>(null);
  // Out of 100 by the link's weights (2026-10-02); older calls show marks
  // out of 10, as they were scored.
  const answers = interview.answers ?? [];
  const weighted = answers.some((answer) => answer.weight != null);
  const total = answers.reduce((sum, answer) => sum + (answer.points ?? 0), 0);
  const result = interview.result ? RESULT[interview.result] : null;

  /** Just this answer: from where it starts, stopping where it ends. */
  const play = (answer: InterviewAnswer) => {
    const player = audio.current;
    if (!player || answer.startMs === null) return;
    player.currentTime = answer.startMs / 1000;
    const until = answer.endMs === null ? null : answer.endMs / 1000;
    const stop = () => {
      if (until !== null && player.currentTime >= until) {
        player.pause();
        player.removeEventListener('timeupdate', stop);
      }
    };
    player.addEventListener('timeupdate', stop);
    void player.play();
  };

  return (
    <div>
      <div className="flex flex-wrap items-center gap-2">
        {result && (
          <span
            className={cn('rounded-full border px-2.5 py-0.5 text-[12px] font-medium', result.tone)}
          >
            {result.label}
          </span>
        )}
        {interview.completedAt && (
          <span className="text-[12px] text-ink-subtle">
            {DATE.format(new Date(interview.completedAt))}
          </span>
        )}
        {/* A restart is worth knowing about when reading the result: the
            candidate had heard the call before (2026-10-01). */}
        {interview.attempts > 1 && (
          <span className="text-[12px] text-ink-subtle">
            Completed on attempt {interview.attempts}
          </span>
        )}
        {/* Asked about other things on the call (2026-10-01): warned each
            time, and the call ended on the fourth. */}
        {interview.offTopicCount > 0 && (
          <span className="text-[12px] text-review">
            Went off topic{' '}
            {interview.offTopicCount === 1 ? 'once' : `${interview.offTopicCount} times`}
            {interview.endedOffTopic ? ', call ended' : ''}
          </span>
        )}
      </div>
      {interview.summary && (
        <p className="mt-3 text-[13.5px] leading-[1.6] text-ink">{interview.summary}</p>
      )}
      {/* Who took the call (2026-09-29): for the HR to compare with the
          person they meet. Only once there is a call to have taken them. */}
      {interview.photoCount > 0 ? (
        <div className="mt-4">
          <p className="mb-1.5 text-[12px] text-ink-muted">Photos from the call</p>
          <InterviewPhotos
            applicationId={applicationId}
            count={interview.photoCount}
            label="from the call"
            className="flex flex-wrap gap-2"
            thumbClassName="h-24 w-32"
          />
        </div>
      ) : (
        interview.status === 'COMPLETED' && (
          <p className="mt-4 text-[12px] text-ink-muted">No photos from this call.</p>
        )
      )}
      {interview.hasRecording && (
        <audio
          ref={audio}
          controls
          preload="none"
          src={interviewRecordingUrl(applicationId)}
          className="mt-4 w-full"
        >
          <track kind="captions" />
        </audio>
      )}
      {weighted && (
        <p className="mt-4 text-[13px] font-semibold text-ink">AI phone screen: {total}/100</p>
      )}
      <ol className="mt-4 divide-y divide-line-soft border-t border-line-soft">
        {(interview.answers ?? []).map((answer, index) => (
          <li key={index} className="py-3">
            <div className="flex items-start justify-between gap-3">
              <p className="text-[13px] font-medium text-ink">
                {index + 1}. {answer.question}
              </p>
              <span className="shrink-0 text-[12px] font-medium text-ink-muted tabular-nums">
                {answerMark(answer)}
              </span>
            </div>
            <p className="mt-1 text-[13px] leading-[1.6] text-ink-muted">
              {answer.answer || <span className="text-ink-subtle">Nothing was said.</span>}
            </p>
            <p className="mt-1 text-[12px] text-ink-subtle">{answer.reason}</p>
            {interview.hasRecording && answer.startMs !== null && (
              <Button variant="quiet" size="sm" className="mt-1" onClick={() => play(answer)}>
                <Play size={12} /> Play answer
              </Button>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}

/** One answer's mark: its points of the question's weight on a weighted call,
 * "flag" for a question worth nothing (notice, salary), out of 10 before. */
function answerMark(answer: InterviewAnswer): string {
  if (answer.weight != null) {
    if (answer.weight === 0) return answer.answered ? 'Noted' : 'Not answered';
    return `${answer.points ?? 0}/${answer.weight}`;
  }
  return answer.answered ? `${answer.score}/10` : 'Not answered';
}
