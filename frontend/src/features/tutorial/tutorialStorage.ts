type Listener = () => void;
const openListeners = new Set<Listener>();

/**
 * Whether this device has seen the tour. **Per device on purpose**: somebody
 * signing in on a new laptop or phone is shown it again, which is when a
 * reminder of where things are is worth having.
 *
 * Versioned, so a tour rewritten for a new flow can be shown once more.
 */
const SEEN_KEY = 'hr-mitra.tutorial.v1';

/** Storage can be missing or refuse (a private window, blocked site data);
 * then the tour shows and simply is not remembered, it never breaks the page. */
export function hasSeenTutorial(): boolean {
  try {
    return window.localStorage.getItem(SEEN_KEY) !== null;
  } catch {
    return false;
  }
}

export function markTutorialSeen(): void {
  try {
    window.localStorage.setItem(SEEN_KEY, new Date().toISOString());
  } catch {
    // Not remembered on this device; it will show again next time.
  }
}

/** "Take the tour" from the account menu. */
export function openTutorial(): void {
  for (const listener of openListeners) listener();
}

/** Returns the unsubscribe function. */
export function onOpenTutorial(listener: Listener): () => void {
  openListeners.add(listener);
  return () => openListeners.delete(listener);
}
