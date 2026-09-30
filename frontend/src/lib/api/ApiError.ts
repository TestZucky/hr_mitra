import type { FieldProblem, Problem } from './problem';

/**
 * Every way a request can fail, as one type.
 *
 * A screen should never have to tell a 422 from a dropped connection by looking
 * at two different shapes. `status` is `0` when the request never got an answer,
 * offline, DNS, a CORS refusal, which is the one case with no `code` from
 * the server and the one where retrying is worth offering.
 */
export class ApiError extends Error {
  /** HTTP status, or `0` when the request never reached the API. */
  readonly status: number;
  /** The machine-readable contract: `EMAIL_NOT_VERIFIED`, `JOB_CLOSED`. Branch on
   * this, never on `message`, which is written for a person and will be reworded. */
  readonly code: string;
  /** Per-field messages from a 422, ready to put next to the input that caused one. */
  readonly fieldErrors: FieldProblem[];
  /** Quote this in a support conversation; it ties the failure to the server's logs. */
  readonly traceId?: string;
  /** From `Retry-After` on a 429: how long until trying again is worth it.
   * Absent unless the server sent it, and it only does when it knows. */
  readonly retryAfterSeconds?: number;

  constructor(init: {
    status: number;
    code: string;
    message: string;
    fieldErrors?: FieldProblem[];
    traceId?: string;
    retryAfterSeconds?: number;
  }) {
    super(init.message);
    this.name = 'ApiError';
    this.status = init.status;
    this.code = init.code;
    this.fieldErrors = init.fieldErrors ?? [];
    this.traceId = init.traceId;
    this.retryAfterSeconds = init.retryAfterSeconds;
  }

  /** The message for one field, if the server refused it. */
  fieldError(field: string): string | undefined {
    return this.fieldErrors.find((problem) => problem.field === field)?.message;
  }

  /** Nothing answered: offline, DNS, or a CORS refusal the browser turned into
   * a network failure. Worth offering a retry for; a 4xx is not. */
  get isNetworkFailure(): boolean {
    return this.status === 0;
  }

  static fromProblem(problem: Problem, retryAfterSeconds?: number): ApiError {
    return new ApiError({
      status: problem.status,
      code: problem.code,
      // `detail` is the sentence written for the user; `title` is the generic
      // one. Neither is guaranteed, so there is always something to show.
      message: problem.detail ?? problem.title ?? 'Something went wrong.',
      fieldErrors: problem.errors,
      traceId: problem.traceId,
      retryAfterSeconds,
    });
  }
}

/** Codes the UI branches on. Kept here so a rename is one edit and a typo in a
 * comparison is a type error, not a branch that silently never runs. */
export const ErrorCode = {
  unauthenticated: 'UNAUTHENTICATED',
  emailNotVerified: 'EMAIL_NOT_VERIFIED',
  tooManyRequests: 'TOO_MANY_REQUESTS',
  validation: 'VALIDATION_ERROR',
  requestTooLarge: 'REQUEST_TOO_LARGE',
  unsupportedFileType: 'UNSUPPORTED_FILE_TYPE',
  /** A decision was made against a copy of the candidate that has since moved,
   * another tab, or a screening that landed while the page sat open. */
  staleApplication: 'STALE_APPLICATION',
  /** Signing up with an address that already has an account (409). */
  accountExists: 'ACCOUNT_EXISTS',
  /** Signing in, or asking for a reset code, with an address nobody has. */
  noAccount: 'NO_ACCOUNT',
  /** The request never reached the API. Ours, not the server's. */
  networkFailure: 'NETWORK_FAILURE',
} as const;
