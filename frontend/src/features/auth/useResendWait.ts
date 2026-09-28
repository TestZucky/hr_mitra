import { useEffect, useState } from 'react';

/** How long "Send a new code" waits after a code goes out. The server holds
 * the same minute and sends nothing inside it, so the button says so rather
 * than seeming to work. */
export const RESEND_WAIT_SECONDS = 60;

/**
 * The wait before another code may be asked for: `secondsLeft` counts down to
 * 0, and `start` begins it again once a code has gone out. Pass `startedNow`
 * when the screen opens on a code that was just sent.
 */
export function useResendWait(startedNow = false) {
  const [until, setUntil] = useState<number | null>(() =>
    startedNow ? Date.now() + RESEND_WAIT_SECONDS * 1000 : null,
  );
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (until === null) return;
    const timer = setInterval(() => {
      const at = Date.now();
      setNow(at);
      if (at >= until) setUntil(null);
    }, 1000);
    return () => clearInterval(timer);
  }, [until]);

  const start = () => {
    const at = Date.now();
    setNow(at);
    setUntil(at + RESEND_WAIT_SECONDS * 1000);
  };

  const secondsLeft = until === null ? 0 : Math.max(0, Math.ceil((until - now) / 1000));
  return { secondsLeft, start };
}

/** "Send a new code in 0:42", or just "Send a new code" once it may be. */
export function resendLabel(secondsLeft: number): string {
  if (secondsLeft <= 0) return 'Send a new code';
  const minutes = Math.floor(secondsLeft / 60);
  const seconds = String(secondsLeft % 60).padStart(2, '0');
  return `Send a new code in ${minutes}:${seconds}`;
}
