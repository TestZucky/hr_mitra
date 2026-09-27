type Listener = () => void;
const listeners = new Set<Listener>();

/**
 * Say that something happened that may have reached a rating milestone, a
 * batch of CVs sent. The prompt, mounted once in the app's shell, asks the
 * API whether one is due; the screen that uploaded knows nothing about it.
 */
export function mayHaveReachedMilestone(): void {
  for (const listener of listeners) listener();
}

/** Returns the unsubscribe function. */
export function onMilestoneMaybeReached(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
