import { Briefcase, LogOut, Phone, Settings, Users, type LucideIcon } from 'lucide-react';
import { Link, NavLink } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { useAuth } from '@/features/auth/useAuth';
import { cn } from '@/lib/cn';
import { getInitials } from '@/lib/format';
import { paths } from '@/routes/paths';

interface NavItem {
  icon: LucideIcon;
  label: string;
  to: string;
  /** Whether the item lights up when its route is active. */
  highlightActive: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { icon: Briefcase, label: 'Jobs', to: paths.jobs, highlightActive: true },
  // Candidates are browsed per job for now, so this entry lands on the jobs list.
  { icon: Users, label: 'Candidates', to: paths.jobs, highlightActive: false },
  { icon: Phone, label: 'Calls', to: paths.calls, highlightActive: true },
  { icon: Settings, label: 'Settings', to: paths.settings, highlightActive: true },
];

const NAV_LINK =
  'flex w-full items-center gap-2 rounded-control px-2.5 py-[7px] text-[14px] transition-colors touch:py-3';
const NAV_LINK_IDLE = 'text-ink-muted hover:bg-surface-hover';

interface SidebarProps {
  /** Called when a nav link is followed, so an enclosing drawer can close. */
  onNavigate?: () => void;
  className?: string;
}

export function Sidebar({ onNavigate, className }: SidebarProps) {
  const { user, logout } = useAuth();

  return (
    <aside className={cn('flex w-[220px] flex-col bg-canvas', className)}>
      <div className="border-b border-line px-5 pt-5 pb-4">
        <BrandMark />
      </div>

      <nav aria-label="Main" className="flex-1 p-2">
        {NAV_ITEMS.map(({ icon: Icon, label, to, highlightActive }) => {
          const content = (
            <>
              <Icon size={16} strokeWidth={1.75} />
              {label}
            </>
          );

          if (!highlightActive) {
            return (
              <Link
                key={label}
                to={to}
                onClick={onNavigate}
                className={cn(NAV_LINK, NAV_LINK_IDLE)}
              >
                {content}
              </Link>
            );
          }
          return (
            <NavLink
              key={label}
              to={to}
              onClick={onNavigate}
              className={({ isActive }) =>
                cn(NAV_LINK, isActive ? 'bg-surface-active font-medium text-ink' : NAV_LINK_IDLE)
              }
            >
              {content}
            </NavLink>
          );
        })}
      </nav>

      {user && (
        <div className="flex items-center gap-2 border-t border-line p-3">
          <div
            aria-hidden="true"
            className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary-soft text-[12px] font-semibold text-primary"
          >
            {getInitials(user.name)}
          </div>
          <div className="flex-1 overflow-hidden leading-[1.3]">
            <div className="truncate text-[13px] font-medium text-ink">{user.name}</div>
            {/* The company, where the mock invented a role. Falls back to the
                address rather than leaving a blank line, since `companyName`
                can be absent on an account made before it was asked for. */}
            <div className="truncate text-[12px] text-ink-muted">
              {user.companyName ?? user.email}
            </div>
          </div>
          <button
            type="button"
            onClick={logout}
            title="Log out"
            aria-label="Log out"
            className="cursor-pointer p-0.5 text-ink-subtle transition-colors hover:text-ink-muted touch:-m-[13px] touch:p-[15px]"
          >
            <LogOut size={14} strokeWidth={1.75} />
          </button>
        </div>
      )}
    </aside>
  );
}
