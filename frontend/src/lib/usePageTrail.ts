import { useCallback, useState } from 'react';

/**
 * Previous / Next over a cursor-paged list.
 *
 * The API pages forward from a cursor and knows nothing of page numbers, so
 * going back means remembering where each page started: this is that memory,
 * the cursor of every page on the way to the current one.
 *
 * **A trail belongs to the filters it was walked under.** `key` names them,
 * and a different key is page one again — a cursor issued for one filter
 * pages through the wrong list under another. Derived rather than reset in an
 * effect, so there is no render in which the new filter holds the old cursor.
 */
export interface PageTrail {
  /** Where the current page starts; `null` for the first. */
  cursor: string | null;
  /** Zero-based. */
  index: number;
  next: (cursor: string) => void;
  previous: () => void;
}

export function usePageTrail(key: string): PageTrail {
  const [state, setState] = useState<{ key: string; trail: (string | null)[] }>({
    key,
    trail: [null],
  });
  const trail = state.key === key ? state.trail : [null];

  const next = useCallback(
    (cursor: string) =>
      setState((previous) => ({
        key,
        trail: [...(previous.key === key ? previous.trail : [null]), cursor],
      })),
    [key],
  );
  const previous = useCallback(
    () =>
      setState((before) => {
        const walked = before.key === key ? before.trail : [null];
        return { key, trail: walked.length > 1 ? walked.slice(0, -1) : walked };
      }),
    [key],
  );

  return { cursor: trail[trail.length - 1], index: trail.length - 1, next, previous };
}
