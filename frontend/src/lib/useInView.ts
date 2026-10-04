import { useEffect, useRef, useState, useSyncExternalStore } from 'react';

/**
 * True once the element has scrolled into view, and true from then on.
 *
 * One-way on purpose: an element that fades out again when it leaves the
 * viewport turns a scroll back up the page into a flicker show, and re-playing
 * an entrance the reader has already seen reads as a glitch rather than polish.
 * The observer is disconnected the moment it fires, so nothing is left watching
 * a section that has finished animating.
 *
 * The default margin pulls the trigger 12% up from the bottom edge, so the
 * animation starts as the element enters rather than when its first pixel
 * technically has, otherwise a fast scroll shows the whole card mid-fade.
 */
export function useInView<T extends Element>(rootMargin = '0px 0px -12% 0px') {
  const ref = useRef<T>(null);
  const [seen, setSeen] = useState(false);
  // No IntersectionObserver (jsdom, an old browser) means no trigger will ever
  // arrive, so show it. The content is the point; the entrance is not. Read
  // through `useSyncExternalStore` because the front page is rendered at build
  // time and then hydrated: while hydrating this gives the build's answer
  // (hidden, as in any browser that has the observer), so the two renders
  // match, then the browser's own (`scripts/prerender.mjs`).
  const noObserver = useSyncExternalStore(
    subscribeToNothing,
    () => typeof IntersectionObserver === 'undefined',
    () => false,
  );
  const inView = seen || noObserver;

  useEffect(() => {
    const element = ref.current;
    if (!element || inView) return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setSeen(true);
          observer.disconnect();
        }
      },
      { rootMargin, threshold: 0.1 },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [inView, rootMargin]);

  return { ref, inView };
}

/** Whether the browser has an observer never changes while the page is open. */
function subscribeToNothing() {
  return () => {};
}
