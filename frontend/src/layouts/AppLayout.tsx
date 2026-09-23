import { Outlet } from 'react-router';
import { TopBar } from './TopBar';

/**
 * Shell for signed-in pages: one top bar, and the routed page under it.
 *
 * **The sidebar is gone, and so is the nav that replaced it.** Neither of its
 * two links was a destination: Jobs was the page you were already on, and
 * Candidates had nowhere of its own to go. What is left is the top bar and the
 * page, and the page has the whole width — which the candidate table, the
 * widest thing in the product, was short of.
 *
 * **No unverified banner.** Signing in is refused until the address is
 * confirmed (T06.4c), so every caller that reaches this layout has one — the
 * banner could not appear, and a banner that cannot appear is a state nobody
 * will remember to keep working. What it used to do now happens where it
 * belongs, on the sign-in screen, at the moment somebody is actually stuck.
 */
export function AppLayout() {
  return (
    <div className="flex min-h-dvh flex-col bg-canvas">
      <TopBar />
      <main className="flex-1">
        <Outlet />
      </main>
    </div>
  );
}
