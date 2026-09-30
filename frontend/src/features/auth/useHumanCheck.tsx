import { useCallback, useState } from 'react';
import { HumanCheck, humanCheckNeeded } from './components/HumanCheck';

/**
 * A form's Turnstile check: the widget to place, the token to send, whether
 * the form may be sent yet, and `spent()` to call after each send. Cloudflare
 * accepts a token once, so every send, answered or refused, gets a fresh
 * widget and a fresh token.
 */
export function useHumanCheck() {
  const [token, setToken] = useState<string | null>(null);
  const [round, setRound] = useState(0);

  const spent = useCallback(() => {
    setToken(null);
    setRound((count) => count + 1);
  }, []);

  return {
    /** Undefined rather than null, so it is left out of a request body. */
    token: token ?? undefined,
    ready: !humanCheckNeeded || token !== null,
    widget: <HumanCheck key={round} onToken={setToken} />,
    spent,
  };
}
