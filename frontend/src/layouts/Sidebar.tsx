import { Briefcase, ChevronsUpDown, History, LogOut, Settings, Users } from 'lucide-react';
import { useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { ConfirmDialog } from '@/components/ui/ConfirmDialog';
import { MENU_ITEM, Menu, MenuSeparator } from '@/components/ui/Menu';
import { useAuth } from '@/features/auth/useAuth';
import { useJobCount } from '@/features/jobs/useJobCount';
import { cn } from '@/lib/cn';
import { getInitials } from '@/lib/format';
import { paths } from '@/routes/paths';

const NAV_LINK =
  'flex w-full items-center gap-2.5 rounded-control px-2.5 py-2 text-[14px] transition-colors duration-150 touch:py-3';
const NAV_LINK_IDLE = 'text-ink-muted hover:bg-surface-hover hover:text-ink';
const NAV_LINK_ACTIVE = 'bg-surface font-medium text-ink shadow-xs';

interface SidebarProps {
  /** Called when a nav link is followed, so an enclosing drawer can close. */
  onNavigate?: () => void;
  className?: string;
}

/**
 * The shell's navigation, and the account it belongs to.
 *
 * **There is no Settings entry.** Settings are about the account, and the
 * account is the thing at the bottom of this sidebar with the person's name
 * on it — so that is what opens them, which is where every product that has
 * this shape puts them and the first place anybody looks. A fourth nav item
 * next to Jobs and Candidates said the settings were a section of the product
 * rather than a page about you.
 *
 * **Candidates is disabled until there is an opening.** It used to link to the
 * jobs list, which is a nav item that silently does something other than what
 * it says; candidates only exist inside an opening, so with none there is
 * genuinely nowhere for it to go and saying so is more use than going
 * somewhere else.
 */
export function Sidebar({ onNavigate, className }: SidebarProps) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { hasJobs } = useJobCount();
  const [confirmingSignOut, setConfirmingSignOut] = useState(false);
  const [signingOut, setSigningOut] = useState(false);

  const signOut = async () => {
    setSigningOut(true);
    try {
      await logout();
    } finally {
      setSigningOut(false);
      setConfirmingSignOut(false);
    }
  };

  const open = (to: string, close: () => void) => () => {
    close();
    onNavigate?.();
    navigate(to);
  };

  return (
    <aside className={cn('flex w-[232px] flex-col bg-surface-sunken', className)}>
      <div className="px-5 pt-5 pb-4">
        <BrandMark />
      </div>

      <nav aria-label="Main" className="flex-1 px-2.5">
        <NavLink
          to={paths.jobs}
          onClick={onNavigate}
          className={({ isActive }) => cn(NAV_LINK, isActive ? NAV_LINK_ACTIVE : NAV_LINK_IDLE)}
        >
          <Briefcase size={16} strokeWidth={1.75} />
          Jobs
        </NavLink>

        {hasJobs ? (
          // Still the jobs list underneath — candidates are browsed per opening
          // — but only once there is an opening to browse them in.
          <Link to={paths.jobs} onClick={onNavigate} className={cn(NAV_LINK, NAV_LINK_IDLE)}>
            <Users size={16} strokeWidth={1.75} />
            Candidates
          </Link>
        ) : (
          <span
            aria-disabled="true"
            title="Candidates live inside an opening. Create one first."
            className={cn(NAV_LINK, 'cursor-not-allowed text-ink-subtle')}
          >
            <Users size={16} strokeWidth={1.75} />
            Candidates
          </span>
        )}
      </nav>

      {user && (
        <div className="p-2.5">
          <Menu
            trigger={({ ref, ...triggerProps }) => (
              <button
                ref={ref}
                type="button"
                className="flex w-full cursor-pointer items-center gap-2.5 rounded-control p-2 text-left transition-colors hover:bg-surface-hover"
                {...triggerProps}
              >
                <span
                  aria-hidden="true"
                  className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary-soft text-[12px] font-semibold text-primary"
                >
                  {getInitials(user.name)}
                </span>
                <span className="min-w-0 flex-1 overflow-hidden leading-[1.35]">
                  <span className="block truncate text-[13px] font-medium text-ink">
                    {user.name}
                  </span>
                  {/* The company, where the mock invented a role. Falls back to
                      the address rather than leaving a blank line, since
                      `companyName` is optional at signup. */}
                  <span className="block truncate text-[12px] text-ink-muted">
                    {user.companyName ?? user.email}
                  </span>
                </span>
                <ChevronsUpDown size={14} strokeWidth={1.75} className="shrink-0 text-ink-subtle" />
              </button>
            )}
          >
            {(close) => (
              <>
                <button
                  type="button"
                  role="menuitem"
                  className={MENU_ITEM}
                  onClick={open(paths.settings, close)}
                >
                  <Settings size={15} strokeWidth={1.75} /> HR settings
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className={MENU_ITEM}
                  onClick={open(paths.activity, close)}
                >
                  <History size={15} strokeWidth={1.75} /> Account activity
                </button>
                <MenuSeparator />
                <button
                  type="button"
                  role="menuitem"
                  className={cn(MENU_ITEM, 'text-reject hover:bg-reject-tint')}
                  onClick={() => {
                    close();
                    setConfirmingSignOut(true);
                  }}
                >
                  <LogOut size={15} strokeWidth={1.75} /> Sign out
                </button>
              </>
            )}
          </Menu>
        </div>
      )}

      <ConfirmDialog
        open={confirmingSignOut}
        title="Sign out?"
        confirmLabel={signingOut ? 'Signing out…' : 'Sign out'}
        busy={signingOut}
        onConfirm={signOut}
        onCancel={() => setConfirmingSignOut(false)}
      >
        You will need your email and password to get back in. Anything you have typed but not saved
        will be lost.
      </ConfirmDialog>
    </aside>
  );
}
