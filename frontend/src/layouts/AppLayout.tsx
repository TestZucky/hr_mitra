import { Outlet } from 'react-router';
import { UnverifiedBanner } from '@/features/auth/UnverifiedBanner';
import { useIsDesktop } from '@/lib/useMediaQuery';
import { MobileNav } from './MobileNav';
import { Sidebar } from './Sidebar';

/** Shell for signed-in pages: fixed sidebar (top bar + drawer below `lg`) plus the routed page. */
export function AppLayout() {
  const isDesktop = useIsDesktop();

  return (
    <div className="min-h-dvh bg-canvas lg:flex">
      {isDesktop ? (
        <Sidebar className="fixed top-0 left-0 h-dvh border-r border-line" />
      ) : (
        <MobileNav />
      )}
      <main className="flex-1 overflow-y-auto lg:ml-[220px] lg:min-h-dvh">
        {/* Above the page rather than on one of them: what it says is true
            everywhere, and the screen where it matters most is whichever one
            the HR tries first. */}
        <UnverifiedBanner />
        <Outlet />
      </main>
    </div>
  );
}
