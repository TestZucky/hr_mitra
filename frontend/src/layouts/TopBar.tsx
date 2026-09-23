import { Briefcase, ChevronDown, LogOut, UserCog, Users } from 'lucide-react';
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
  'flex items-center gap-1.5 rounded-control px-2.5 py-1.5 text-[13.5px] transition-colors duration-150 touch:min-h-11';
const NAV_LINK_IDLE = 'text-ink-muted hover:bg-surface-hover hover:text-ink';
const NAV_LINK_ACTIVE = 'bg-surface font-medium text-ink shadow-xs';

/**
 * The shell's one piece of chrome: where you are, and whose account it is.
 *
 * **There is no sidebar.** A 232px column held two links and a name, which is
 * an eighth of a laptop screen spent on navigation that never changes — and on
 * a phone it was a drawer, so the same two links cost a tap to see at all.
 * Everything it carried fits on one row, and the page below gets the width.
 *
 * **Two destinations, and that is the product.** Jobs and Candidates. The
 * account lives at the right-hand end, which is where every product with this
 * shape puts it and the first place anybody looks for "my profile" — a third
 * nav item for it would say the profile is a section of the product rather
 * than a page about you.
 *
 * **Candidates is disabled until there is an opening.** It links to the jobs
 * list underneath, because candidates are browsed inside an opening; with no
 * openings there is genuinely nowhere for it to go, and saying so is more use
 * than going somewhere else.
 */
export function TopBar() {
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
    navigate(to);
  };

  return (
    <header className="sticky top-0 z-20 border-b border-line/70 bg-surface-sunken">
      <div className="flex h-14 items-center gap-2 px-4 sm:px-6 lg:px-10">
        {/* Not a link to the landing page: inside the product, home is the
            jobs list, and a brand mark that signs you out of context is a trap
            somebody only falls into once. */}
        <Link to={paths.jobs} aria-label="HR Mitra, go to jobs" className="shrink-0">
          <BrandMark nameClassName="max-sm:hidden" />
        </Link>

        <nav aria-label="Main" className="ml-1 flex shrink-0 items-center gap-0.5 sm:ml-5">
          <NavLink
            to={paths.jobs}
            className={({ isActive }) => cn(NAV_LINK, isActive ? NAV_LINK_ACTIVE : NAV_LINK_IDLE)}
          >
            <Briefcase size={15} strokeWidth={1.75} aria-hidden />
            Jobs
          </NavLink>

          {hasJobs ? (
            <Link to={paths.jobs} className={cn(NAV_LINK, NAV_LINK_IDLE)}>
              <Users size={15} strokeWidth={1.75} aria-hidden />
              Candidates
            </Link>
          ) : (
            <span
              aria-disabled="true"
              title="Candidates live inside an opening. Create one first."
              className={cn(NAV_LINK, 'cursor-not-allowed text-ink-subtle')}
            >
              <Users size={15} strokeWidth={1.75} aria-hidden />
              Candidates
            </span>
          )}
        </nav>

        {user && (
          <Menu
            align="below-right"
            className="ml-auto shrink-0"
            trigger={({ ref, ...triggerProps }) => (
              <button
                ref={ref}
                type="button"
                className="flex cursor-pointer items-center gap-2 rounded-control p-1 pr-1.5 text-left transition-colors hover:bg-surface-hover touch:min-h-11"
                {...triggerProps}
              >
                <span
                  aria-hidden="true"
                  className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary-soft text-[12px] font-semibold text-primary"
                >
                  {getInitials(user.name)}
                </span>
                {/* The name labels the button on a phone too — read from it
                    rather than shown, since a top bar has room for two nav
                    items and an avatar and not much else. */}
                <span className="sr-only">{user.name}</span>
                <span
                  aria-hidden="true"
                  className="hidden max-w-[160px] min-w-0 truncate text-[13px] font-medium text-ink md:block"
                >
                  {user.name}
                </span>
                <ChevronDown size={14} strokeWidth={1.75} className="shrink-0 text-ink-subtle" />
              </button>
            )}
          >
            {(close) => (
              <>
                {/* The company, or the address when there is none — the one
                    thing the trigger no longer has room to show, and what
                    tells two accounts apart. */}
                <div className="px-2.5 pt-1.5 pb-2 text-[12px] text-ink-muted">
                  {user.companyName ?? user.email}
                </div>
                <MenuSeparator />
                <button
                  type="button"
                  role="menuitem"
                  className={MENU_ITEM}
                  onClick={open(paths.profile, close)}
                >
                  <UserCog size={15} strokeWidth={1.75} /> Update your profile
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
        )}
      </div>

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
    </header>
  );
}
