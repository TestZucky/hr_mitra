import { useEffect, useRef, useState } from 'react';

/**
 * Where the reader is inside an element, from 0 before it to 1 once they have
 * scrolled through it. Unlike [[useInView]], which fires once, this tracks the
 * scroll position continuously so a section can be drawn *as* the page moves.
 *
 * The band starts when the element's top is near the bottom of the viewport
 * and closes as it reaches the upper third, plus a share of the element's own
 * height so a tall list (the phone layout) finishes when it has actually been
 * read rather than while its last item is still below the fold.
 */
const START = 0.85;
const END = 0.3;

/** Below this, a change is not worth a render: it is a fraction of a pixel. */
const STEP = 0.005;

export function useScrollProgress<T extends Element>() {
  const ref = useRef<T>(null);
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;

    let frame = 0;

    const measure = () => {
      frame = 0;
      const rect = element.getBoundingClientRect();
      const viewport = window.innerHeight;
      const span = (START - END) * viewport + rect.height * 0.6;
      const next = Math.min(1, Math.max(0, (START * viewport - rect.top) / span));
      setProgress((current) => (Math.abs(current - next) < STEP ? current : next));
    };

    // Scroll fires far more often than the screen repaints, so the work is
    // done once per frame at most and never inside the scroll handler.
    const schedule = () => {
      frame ||= requestAnimationFrame(measure);
    };

    measure();
    window.addEventListener('scroll', schedule, { passive: true });
    window.addEventListener('resize', schedule);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('scroll', schedule);
      window.removeEventListener('resize', schedule);
    };
  }, []);

  return { ref, progress };
}
