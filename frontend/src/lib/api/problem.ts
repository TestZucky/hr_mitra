/**
 * The one error shape this API sends: RFC 9457 problem details, plus the three
 * fields the backend adds (`code`, `errors`, `traceId`).
 *
 * Mirrors `app/core/error_handlers.py`. Every refusal arrives in this shape —
 * a 401, a 409, a 422 with field errors — so the client parses it once and no
 * screen has to guess what an error looks like.
 */

/** One field the server refused, named as the client sent it (camelCase). */
export interface FieldProblem {
  field: string;
  message: string;
}

/** `application/problem+json`, as this API writes it. Optional fields really
 * are absent rather than null: the backend strips empty ones. */
export interface Problem {
  title: string;
  status: number;
  code: string;
  detail?: string;
  errors?: FieldProblem[];
  traceId?: string;
  instance?: string;
}

export const PROBLEM_MEDIA_TYPE = 'application/problem+json';

/**
 * A problem, or `null` when the body is not one.
 *
 * Deliberately total and defensive: this parses what arrives from the network,
 * which includes a proxy's HTML error page, an empty 502 and a truncated body.
 * Anything unrecognisable becomes `null` and the caller falls back to the
 * status — a parser that throws here would replace a useful error with a
 * confusing one.
 */
export function parseProblem(body: unknown): Problem | null {
  if (typeof body !== 'object' || body === null) return null;

  const candidate = body as Record<string, unknown>;
  if (typeof candidate.code !== 'string' || typeof candidate.status !== 'number') return null;

  return {
    title: typeof candidate.title === 'string' ? candidate.title : '',
    status: candidate.status,
    code: candidate.code,
    detail: typeof candidate.detail === 'string' ? candidate.detail : undefined,
    errors: parseFieldProblems(candidate.errors),
    traceId: typeof candidate.traceId === 'string' ? candidate.traceId : undefined,
    instance: typeof candidate.instance === 'string' ? candidate.instance : undefined,
  };
}

function parseFieldProblems(value: unknown): FieldProblem[] | undefined {
  if (!Array.isArray(value)) return undefined;

  const fields = value.flatMap((entry): FieldProblem[] => {
    if (typeof entry !== 'object' || entry === null) return [];
    const { field, message } = entry as Record<string, unknown>;
    return typeof field === 'string' && typeof message === 'string' ? [{ field, message }] : [];
  });
  return fields.length > 0 ? fields : undefined;
}
