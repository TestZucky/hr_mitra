import { CircleCheck, CircleX } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { buttonStyles } from '@/components/ui/buttonStyles';
import { Card } from '@/components/ui/Card';
import { ApiError } from '@/lib/api';
import { paths } from '@/routes/paths';
import { verifyEmail } from './api';

/**
 * Where the verification email's link lands.
 *
 * Signed out on purpose: whoever holds the link is whoever received the email,
 * and that is the whole proof being collected.
 *
 * **Every way a link can fail is one answer.** Expired, forged, consumed, or
 * pointing at an account that has since gone — the API refuses all of them
 * identically, so the page does not invent a distinction it cannot back up.
 *
 * What it can do is offer the way out, which is the same in each case: try to
 * sign in. With the right password that now lands on "Confirm your email
 * first", which has the button that sends a fresh link (T06.4c). It used to
 * say "sign in and we can send you another one", which stopped being true the
 * day signing in started requiring a confirmed address — the sentence
 * described a screen you could no longer reach.
 */

type Outcome = 'checking' | 'verified' | 'failed';

export function VerifyPage() {
  const [params] = useSearchParams();
  const token = params.get('token') ?? '';
  const [outcome, setOutcome] = useState<Outcome>(token ? 'checking' : 'failed');
  const [message, setMessage] = useState<string | null>(null);

  // A link with no token never reaches the API: there is nothing to ask about,
  // and a request would only turn it into the same refusal more slowly.
  const request = useMemo(() => (token ? verifyEmail(token) : null), [token]);

  useEffect(() => {
    if (request === null) return;
    let isCurrent = true;

    request
      .then(() => {
        if (isCurrent) setOutcome('verified');
      })
      .catch((cause: unknown) => {
        if (!isCurrent) return;
        setMessage(cause instanceof ApiError ? cause.message : null);
        setOutcome('failed');
      });

    return () => {
      isCurrent = false;
    };
  }, [request]);

  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas px-4 py-8">
      <div className="w-full max-w-[360px]">
        <Link to={paths.landing} className="mb-10 flex justify-center">
          <BrandMark size="lg" />
        </Link>

        <Card className="p-6 text-center sm:p-8">
          {outcome === 'checking' && (
            <p className="text-[13px] text-ink-muted">Confirming your email address…</p>
          )}

          {outcome === 'verified' && (
            <>
              <CircleCheck
                size={28}
                strokeWidth={1.5}
                className="mx-auto mb-4 text-primary"
                aria-hidden
              />
              <h1 className="mb-1.5 text-[18px] font-semibold tracking-[-0.3px] text-ink">
                Email confirmed
              </h1>
              {/* No session: verifying proves the address, not who is at the
                  keyboard. Signing in is still a password. */}
              <p className="mb-6 text-[13px] leading-[1.6] text-ink-muted">
                Your address is confirmed. Sign in to start screening candidates.
              </p>
              <Link to={paths.login} className={buttonStyles({ className: 'justify-center' })}>
                Sign in
              </Link>
            </>
          )}

          {outcome === 'failed' && (
            <>
              <CircleX
                size={28}
                strokeWidth={1.5}
                className="mx-auto mb-4 text-reject"
                aria-hidden
              />
              <h1 className="mb-1.5 text-[18px] font-semibold tracking-[-0.3px] text-ink">
                This link did not work
              </h1>
              {/* The API refuses an expired, forged and already-used link in the
                  same words, so this says what is true of all three rather than
                  guessing which one it was. */}
              <p className="mb-6 text-[13px] leading-[1.6] text-ink-muted">
                {message ?? 'This verification link is invalid or has expired.'} Enter your email
                and password below and we'll offer you a fresh one.
              </p>
              <Link to={paths.login} className={buttonStyles({ fullWidth: true })}>
                Go to sign in
              </Link>
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
