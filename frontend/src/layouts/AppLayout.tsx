import { Suspense } from 'react';
import { Outlet } from 'react-router';
import { RatingPrompt } from '@/features/feedback/RatingPrompt';
import { Tutorial } from '@/features/tutorial/Tutorial';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';

/**
 * Shell for signed-in pages: the sidebar on a desktop, the top bar above the
 * page at every width, and the routed page under it.
 *
 * **The sidebar is back** now that there are three places to go, the
 * overview, the jobs and the candidates, rather than two links, one of which
 * was the page you were already on. Below `lg` it is the top bar that carries
 * them, because a 232px column is a third of a phone.
 *
 * **No unverified banner.** Signing in is refused until the address is
 * confirmed (T06.4c), so every caller that reaches this layout has one.
 */
export function AppLayout() {
  return (
    <div className="flex min-h-dvh bg-canvas">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="flex-1">
          {/* Each screen is downloaded when first opened (`AppRoutes`): the
              sidebar and top bar stay while it arrives. */}
          <Suspense fallback={null}>
            <Outlet />
          </Suspense>
        </main>
      </div>
      <RatingPrompt />
      <Tutorial />
    </div>
  );
}
