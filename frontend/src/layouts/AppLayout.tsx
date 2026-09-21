import { Outlet } from 'react-router';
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
        <Outlet />
      </main>
    </div>
  );
}
