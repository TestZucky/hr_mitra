import { Outlet } from 'react-router';
import { Sidebar } from './Sidebar';

/** Shell for signed-in pages: fixed sidebar plus the routed page content. */
export function AppLayout() {
  return (
    <div className="flex min-h-screen bg-canvas">
      <Sidebar />
      <main className="ml-[220px] min-h-screen flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  );
}
