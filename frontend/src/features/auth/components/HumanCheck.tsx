import { useEffect, useRef, useState } from 'react';
import { turnstileSiteKey } from '@/lib/env';

/**
 * Cloudflare Turnstile: proof that a real browser is asking, before signup,
 * "Send a new code" or "Forgot password?" emails anybody
 * (`backend/app/core/turnstile.py`). For most people it passes on its own; a
 * suspicious browser is shown one checkbox.
 *
 * **Renders nothing without a site key**, which is local: the API then checks
 * nothing either. Use it through `useHumanCheck`, which also replaces the
 * token after each use, since Cloudflare accepts a token once.
 */

// Cloudflare's normal widget is 300px wide, more than a form has on a narrow
// phone; below that it gets the compact one.
const MIN_FLEXIBLE_WIDTH = 300;

const SCRIPT_SRC = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';

interface Turnstile {
  render(
    element: HTMLElement,
    options: {
      sitekey: string;
      size: 'flexible' | 'compact';
      callback: (token: string) => void;
      'expired-callback': () => void;
      'error-callback': () => void;
    },
  ): string;
  remove(widgetId: string): void;
}

declare global {
  interface Window {
    turnstile?: Turnstile;
  }
}

export const humanCheckNeeded = turnstileSiteKey !== '';

let loading: Promise<Turnstile> | null = null;

/** Cloudflare's script, loaded once per page and only where a form needs it. */
function loadTurnstile(): Promise<Turnstile> {
  if (window.turnstile) return Promise.resolve(window.turnstile);
  loading ??= new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = SCRIPT_SRC;
    script.async = true;
    script.onload = () =>
      window.turnstile ? resolve(window.turnstile) : reject(new Error('Turnstile missing'));
    script.onerror = () => {
      // Forgotten, so a later form tries again rather than inheriting this.
      loading = null;
      reject(new Error('Turnstile did not load'));
    };
    document.head.appendChild(script);
  });
  return loading;
}

export function HumanCheck({ onToken }: { onToken: (token: string | null) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!humanCheckNeeded) return;
    let widgetId: string | undefined;
    let cancelled = false;
    loadTurnstile()
      .then((turnstile) => {
        if (cancelled || !box.current) return;
        widgetId = turnstile.render(box.current, {
          sitekey: turnstileSiteKey,
          size: box.current.clientWidth < MIN_FLEXIBLE_WIDTH ? 'compact' : 'flexible',
          callback: onToken,
          'expired-callback': () => onToken(null),
          'error-callback': () => onToken(null),
        });
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
      if (widgetId) window.turnstile?.remove(widgetId);
    };
  }, [onToken]);

  if (!humanCheckNeeded) return null;
  return (
    <div className="mb-4">
      <div ref={box} />
      {failed && (
        <p role="alert" className="text-[13px] text-reject">
          The check that you&apos;re not a bot didn&apos;t load. Turn off any blocker for this site,
          then reload the page.
        </p>
      )}
    </div>
  );
}
