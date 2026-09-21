import { BrandMark } from '@/components/ui/BrandMark';

/**
 * What the app shows while it is asking the server who is signed in.
 *
 * Brief — one request — but not nothing: a blank page on a slow connection
 * looks broken, and this is the only thing on screen while it lasts. No spinner
 * on purpose; at this length one is more distracting than the wait.
 */
export function AuthPending() {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-canvas px-4">
      <BrandMark size="lg" />
      <span className="sr-only">Checking your session…</span>
    </div>
  );
}
