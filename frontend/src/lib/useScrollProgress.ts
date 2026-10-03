import { useEffect, useRef, useState } from 'react';

/**
 * How far the element has travelled up the screen, from 0 to 1: 0 while its
 * top is below `start` (a fraction of the viewport's height from the top), 1
 * once it has reached `end`, and in between as the reader scrolls.
 *
 * Follows the scroll both ways, unlike `useInView`: this drives a progression
 * the reader is scrubbing through, so scrolling back up is meant to undo it.
 *
 * Starts at 1, and stays there, when nothing will ever move it: no `window`
 * (jsdom without layout still has one, but its rects are all zero) or a reader
 * who asked their system for less motion. The finished state is the content.
 */
export function useScrollProgress<T extends Element>(start = 0.9, end = 0.5) {
  const ref = useRef<T>(null);
  const [progress, setProgress] = useState(() => (reducedMotion() ? 1 : 0));

  useEffect(() => {
    const element = ref.current;
    if (!element || reducedMotion()) return;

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
  }, [start, end]);

  return { ref, progress };
}

function reducedMotion(): boolean {
  return (
    typeof window === 'undefined' ||
    typeof window.matchMedia !== 'function' ||
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}
