import { useEffect, useRef, useState, useSyncExternalStore } from 'react';

/**
 * How far the element has travelled up the screen, from 0 to 1: 0 while its
 * top is below `start` (a fraction of the viewport's height from the top), 1
 * once it has reached `end`, and in between as the reader scrolls.
 *
 * Follows the scroll both ways, unlike `useInView`: this drives a progression
 * the reader is scrubbing through, so scrolling back up is meant to undo it.
 *
 * Goes to 1, and stays there, when nothing will ever move it: no
 * `matchMedia` (jsdom, whose rects are all zero anyway) or a reader who asked
 * their system for less motion. The finished state is the content.
 *
 * The front page is rendered at build time with no `window` and then
 * hydrated, and the first render has to match on both sides or React keeps the
 * server's version. `useSyncExternalStore` is what makes that hold: it renders
 * the server's answer (motion allowed, so 0) while hydrating, then the
 * browser's (`scripts/prerender.mjs`).
 */
export function useScrollProgress<T extends Element>(start = 0.9, end = 0.5) {
  const ref = useRef<T>(null);
  const [progress, setProgress] = useState(0);
  const still = useSyncExternalStore(subscribeToNothing, reducedMotion, () => false);

  useEffect(() => {
    const element = ref.current;
    if (!element || still) return;

    let frame = 0;
    const measure = () => {
      frame = 0;
      const height = window.innerHeight;
      const top = element.getBoundingClientRect().top;
      const travelled = (start * height - top) / ((start - end) * height);
      setProgress(Math.min(1, Math.max(0, travelled)));
    };
    // One measurement per frame however many scroll events arrive in it.
    const onScroll = () => {
      if (frame === 0) frame = requestAnimationFrame(measure);
    };

    measure();
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => {
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
      if (frame !== 0) cancelAnimationFrame(frame);
    };
  }, [start, end, still]);

  return { ref, progress: still ? 1 : progress };
}

/** The preference is read once; a reader changing it mid-page gets it on the
 * next load, as before. */
function subscribeToNothing() {
  return () => {};
}

function reducedMotion(): boolean {
  return (
    typeof window.matchMedia !== 'function' ||
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}
