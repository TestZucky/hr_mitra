import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiError } from '@/lib/api';
import type { JobRequirements, Requirement } from '@/types';
import { fetchRequirements, saveRequirements } from './api';

/**
 * What one opening asks for, and the way to change it.
 *
 * Same shape as `useJob`: a question, and an answer that says which question it
 * answers, so loading is what it means for the two to disagree rather than a
 * flag somebody has to remember to turn off.
 *
 * Saving writes the answer the server sent back rather than the list that was
 * sent up. They are not always the same — the server normalises what it stores
 * — and the status only it knows (`READY` after a correction) is half of what
 * the card shows.
 */

export interface RequirementsState {
  /** The list, and whether anybody has read it. `null` until it arrives. */
  answer: JobRequirements | null;
  status: 'loading' | 'ready' | 'error';
  error: ApiError | null;
  retry: () => void;
  /** Rejects with `ApiError` for the caller to show; the list is left alone. */
  save: (requirements: Requirement[]) => Promise<void>;
  saving: boolean;
}

interface Answered {
  question: { jobId: string; attempt: number };
  requirements: JobRequirements | null;
  error: ApiError | null;
}

export function useRequirements(jobId: string): RequirementsState {
  const [attempt, setAttempt] = useState(0);
  const [answered, setAnswered] = useState<Answered | null>(null);
  const [saving, setSaving] = useState(false);

  const question = useMemo(() => ({ jobId, attempt }), [jobId, attempt]);

  useEffect(() => {
    const controller = new AbortController();

    fetchRequirements(question.jobId, controller.signal)
      .then((requirements) => setAnswered({ question, requirements, error: null }))
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setAnswered({ question, requirements: null, error: asApiError(cause) });
      });

    return () => controller.abort();
  }, [question]);

  const retry = useCallback(() => setAttempt((previous) => previous + 1), []);

  const save = useCallback(
    async (requirements: Requirement[]) => {
      setSaving(true);
      try {
        const saved = await saveRequirements(question.jobId, requirements);
        // Under the same question, so this counts as the current answer and the
        // card does not flash back to "loading" after a save.
        setAnswered({ question, requirements: saved, error: null });
      } finally {
        setSaving(false);
      }
    },
    [question],
  );

  const isCurrent = answered !== null && answered.question === question;
  if (!isCurrent) {
    return { answer: null, status: 'loading', error: null, retry, save, saving };
  }
  return {
    answer: answered.requirements,
    status: answered.error ? 'error' : 'ready',
    error: answered.error,
    retry,
    save,
    saving,
  };
}

function asApiError(cause: unknown): ApiError {
  return cause instanceof ApiError
    ? cause
    : new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Something went wrong.' });
}
