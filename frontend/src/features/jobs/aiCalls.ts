/**
 * An opening's AI phone screen choice as the forms hold it (2026-10-02). The
 * limit is a string while it is typed, like every number in the forms; empty
 * is no limit beyond the plan's.
 */
export interface AiCallsValue {
  enabled: boolean;
  limit: string;
}

/** The API's shape of the value: a limit of zero or empty is no limit, and an
 * opening with calls off keeps none. */
export function aiCallsBody(value: AiCallsValue): {
  aiCallsEnabled: boolean;
  aiCallLimit: number | null;
} {
  const limit = Number(value.limit);
  return {
    aiCallsEnabled: value.enabled,
    aiCallLimit: value.enabled && limit > 0 ? limit : null,
  };
}
