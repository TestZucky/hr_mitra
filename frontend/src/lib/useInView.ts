import { useEffect, useRef, useState } from 'react';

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
 * technically has — otherwise a fast scroll shows the whole card mid-fade.
 */
export function useInView<T extends Element>(rootMargin = '0px 0px -12% 0px') {
  const ref = useRef<T>(null);
  // No IntersectionObserver (jsdom, an old browser) means no trigger will ever
  // arrive, so start visible. The content is the point; the entrance is not.
  const [inView, setInView] = useState(() => typeof IntersectionObserver === 'undefined');

  useEffect(() => {
    const element = ref.current;
    if (!element || inView) return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setInView(true);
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
