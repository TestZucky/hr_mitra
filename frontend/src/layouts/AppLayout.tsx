import { Outlet } from 'react-router';
import { JobPresenceProvider } from '@/features/jobs/JobPresenceProvider';
import { useIsDesktop } from '@/lib/useMediaQuery';
import { MobileNav } from './MobileNav';
import { Sidebar } from './Sidebar';

/**
 * Shell for signed-in pages: fixed sidebar (top bar + drawer below `lg`) plus
 * the routed page.
 *
 * **No unverified banner any more.** Signing in is refused until the address is
 * confirmed (T06.4c), so every caller that reaches this layout has one — the
 * banner could not appear, and a banner that cannot appear is a state nobody
 * will remember to keep working. What it used to do now happens where it
 * belongs, on the sign-in screen, at the moment somebody is actually stuck.
 */
export function AppLayout() {
  const isDesktop = useIsDesktop();

  return (
    <JobPresenceProvider>
      <div className="min-h-dvh bg-surface-sunken lg:flex">
        {isDesktop ? <Sidebar className="fixed top-0 left-0 h-dvh" /> : <MobileNav />}
        {/* The page is a sheet on the shell rather than more of the same
            surface: the rounded left edge and the shadow are what separate
            "where you are" from "what you are looking at", which a single flat
            background and a 1px rule never did. */}
        <main className="flex-1 bg-canvas lg:ml-[232px] lg:min-h-dvh lg:rounded-l-lg lg:border-l lg:border-line/60 lg:shadow-[-1px_0_24px_-6px_rgb(24_22_18/0.08)]">
          <Outlet />
        </main>
      </div>
    </JobPresenceProvider>
  );
}
