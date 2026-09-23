import { Outlet } from 'react-router';
import { JobPresenceProvider } from '@/features/jobs/JobPresenceProvider';
import { TopBar } from './TopBar';

/**
 * Shell for signed-in pages: one top bar, and the routed page under it.
 *
 * **The sidebar is gone.** It held two links and the account, cost 232px of
 * every laptop screen, and on a phone was a drawer that hid the same two links
 * behind a tap. All of it fits on one row, and the page gets the width back —
 * which the candidate table, the widest thing in the product, was short of.
 *
 * **No unverified banner.** Signing in is refused until the address is
 * confirmed (T06.4c), so every caller that reaches this layout has one — the
 * banner could not appear, and a banner that cannot appear is a state nobody
 * will remember to keep working. What it used to do now happens where it
 * belongs, on the sign-in screen, at the moment somebody is actually stuck.
 */
export function AppLayout() {
  return (
    <JobPresenceProvider>
      <div className="flex min-h-dvh flex-col bg-canvas">
        <TopBar />
        <main className="flex-1">
          <Outlet />
        </main>
      </div>
    </JobPresenceProvider>
  );
}
