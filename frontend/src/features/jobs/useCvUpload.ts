import { useCallback, useMemo, useState } from 'react';
import { mayHaveReachedMilestone } from '@/features/feedback/milestones';
import { ApiError } from '@/lib/api';
import { uploadCvs } from './api';
import { MAX_CV_BATCH_BYTES, MAX_CV_BYTES, MAX_CV_FILES } from './constants';

/**
 * A batch of CVs on its way to an opening, one row at a time.
 *
 * Not the question-and-answer shape the read hooks use (`useJob`,
 * `useRequirements`): nothing is being asked here. This holds a list the HR
 * built by picking files, and what became of each of them, which survives the
 * answer rather than being replaced by it, because "three added, one was not a
 * PDF" is the whole point of the screen.
 *
 * **One request for the batch, not one per file.** The server checks the free
 * allowance once and refuses a batch whole (D10), so splitting the upload would
 * turn one honest refusal into a partial spend nobody asked for. What that
 * costs is byte-level progress: `fetch` reports none, and every file flips from
 * `uploading` to its outcome together.
 *
 * **Retry sends only what has not landed.** A file the *server judged*, not a
 * PDF, a duplicate, too large, is `rejected` and sending it again would get
 * the same answer, so it is removed rather than retried. A file the request
 * never got an answer about is `failed`, and that is what a retry is for.
 */

export type CvState =
  /** Picked, not sent yet. */
  | 'waiting'
  /** In the request that is in flight. */
  | 'uploading'
  /** The server took it and queued a screening. */
  | 'added'
  /** The server looked at it and would not take it. Sending it again is the
   * same answer; the reason says what to do instead. */
  | 'rejected'
  /** The request never came back, so nothing is known about this file. Worth
   * sending again. */
  | 'failed';

export interface PickedCv {
  /** Stable across renders and retries. Not the name, two files dragged from
   * two folders can share one, and not the index, which shifts on remove. */
  key: number;
  name: string;
  size: number;
  state: CvState;
  /** Why *this file* was not added, the server's own wording for a `rejected`
   * one. Absent for a `failed` row: what went wrong there was the request, and
   * `error` carries that once instead of on every row it applies to. */
  problem?: string;
  file: File;
}

export interface CvUploadState {
  files: PickedCv[];
  /** How many would be sent by `send()`, waiting, plus anything to retry. */
  pendingCount: number;
  addedCount: number;
  /** The application ids of every CV added since the list was last cleared,
   * for the card to follow while the worker reads them. */
  addedIds: string[];
  uploading: boolean;
  /**
   * Why the batch cannot be sent as it stands, too many files, or more bytes
   * than one request may carry. Said before the upload rather than after it,
   * which is the only reason the limits are duplicated on this side.
   */
  batchProblem: string | null;
  /** The last request-level refusal, for the card to explain. Per-file
   * refusals are on the rows instead. */
  error: ApiError | null;
  add: (files: File[]) => void;
  remove: (key: number) => void;
  /** Sends everything pending. Never rejects, what happened is in the rows. */
  send: () => Promise<void>;
  /** Start again with an empty list, after a batch has landed. */
  reset: () => void;
  /** Forget the CVs already added, keeping any row still to send or fix. */
  clearAdded: () => void;
}

const MEGABYTE = 1024 * 1024;

const TOO_LARGE = `This file is larger than the ${MAX_CV_BYTES / MEGABYTE} MB limit.`;
const TOO_MANY = `Send at most ${MAX_CV_FILES} CVs at a time. Remove some, or upload in two goes.`;
const TOO_HEAVY =
  `That is more than ${MAX_CV_BATCH_BYTES / MEGABYTE} MB in one go. ` +
  'Remove some, or upload in two goes.';

let nextKey = 0;

function pick(file: File): PickedCv {
  // Size is the one thing worth refusing here. The *type* is deliberately not
  // checked: the server decides that by reading the file, so a PDF whose name
  // says otherwise is still a CV, and a second opinion in the browser would
  // only ever be the wrong one.
  const tooLarge = file.size > MAX_CV_BYTES;
  return {
    key: (nextKey += 1),
    name: file.name,
    size: file.size,
    state: tooLarge ? 'rejected' : 'waiting',
    problem: tooLarge ? TOO_LARGE : undefined,
    file,
  };
}

/** Whether `send()` would include this row. */
function isPending(cv: PickedCv): boolean {
  return cv.state === 'waiting' || cv.state === 'failed';
}

export function useCvUpload(jobId: string | null): CvUploadState {
  const [files, setFiles] = useState<PickedCv[]>([]);
  const [addedIds, setAddedIds] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const add = useCallback((picked: File[]) => {
    setError(null);
    setFiles((current) => [...current, ...picked.map(pick)]);
  }, []);

  const remove = useCallback((key: number) => {
    setError(null);
    setFiles((current) => current.filter((cv) => cv.key !== key));
  }, []);

  const reset = useCallback(() => {
    setError(null);
    setFiles([]);
    setAddedIds([]);
  }, []);

  const clearAdded = useCallback(() => {
    setFiles((current) => current.filter((cv) => cv.state !== 'added'));
    setAddedIds([]);
  }, []);

  const pending = useMemo(() => files.filter(isPending), [files]);

  const batchProblem = useMemo(() => {
    if (pending.length > MAX_CV_FILES) return TOO_MANY;
    const bytes = pending.reduce((total, cv) => total + cv.size, 0);
    return bytes > MAX_CV_BATCH_BYTES ? TOO_HEAVY : null;
  }, [pending]);

  const send = useCallback(async () => {
    if (pending.length === 0 || batchProblem !== null) return;

    // The keys of what is being sent, in the order they go, the server reports
    // each file by its index in the request, so this is what turns that index
    // back into a row on screen.
    const sending = pending.map((cv) => cv.key);
    setError(null);
    setUploading(true);
    setFiles((current) => current.map((cv) => (isPending(cv) ? uploadingNow(cv) : cv)));

    try {
      const result = await uploadCvs(
        jobId,
        pending.map((cv) => cv.file),
      );
      const outcomes = new Map<number, Partial<PickedCv>>();
      for (const item of result.accepted) {
        outcomes.set(sending[item.index], { state: 'added', problem: undefined });
      }
      for (const item of result.rejected) {
        outcomes.set(sending[item.index], { state: 'rejected', problem: item.message });
      }
      setFiles((current) =>
        current.map((cv) => (outcomes.has(cv.key) ? { ...cv, ...outcomes.get(cv.key) } : cv)),
      );
      if (result.accepted.length > 0) {
        setAddedIds((current) => [
          ...current,
          ...result.accepted.map((item) => item.applicationId),
        ]);
      }
      if (result.accepted.length > 0) mayHaveReachedMilestone();
    } catch (cause) {
      const failure = asApiError(cause);
      setError(failure);
      // Back to something worth retrying, and never `rejected`: the server did
      // not judge these files, it did not answer about them at all.
      //
      // The reason is deliberately **not** copied onto each row. One refusal
      // covers the whole request, and a hundred rows each repeating "That is
      // 100 CVs and 17 of your 25 free ones are left" buries the one sentence
      // that matters. `error` carries it, once, and the rows say only that they
      // did not go.
      const affected = new Set(sending);
      setFiles((current) =>
        current.map((cv) =>
          affected.has(cv.key) ? { ...cv, state: 'failed', problem: undefined } : cv,
        ),
      );
    } finally {
      setUploading(false);
    }
  }, [jobId, pending, batchProblem]);

  return {
    files,
    pendingCount: pending.length,
    addedCount: files.filter((cv) => cv.state === 'added').length,
    addedIds,
    uploading,
    batchProblem,
    error,
    add,
    remove,
    send,
    reset,
    clearAdded,
  };
}

function uploadingNow(cv: PickedCv): PickedCv {
  // The reason from a previous attempt goes with the state it described.
  return { ...cv, state: 'uploading', problem: undefined };
}

function asApiError(cause: unknown): ApiError {
  return cause instanceof ApiError
    ? cause
    : new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Something went wrong.' });
}
