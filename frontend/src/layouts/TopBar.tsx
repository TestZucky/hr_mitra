import { ChartColumn, ChevronDown, LogOut, UserCog } from 'lucide-react';
import { useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { ConfirmDialog } from '@/components/ui/ConfirmDialog';
import { MENU_ITEM, Menu, MenuSeparator } from '@/components/ui/Menu';
import { useAuth } from '@/features/auth/useAuth';
import { cn } from '@/lib/cn';
import { getInitials } from '@/lib/format';
import { paths } from '@/routes/paths';

/**
 * The shell's one piece of chrome: whose account this is, and the way home.
 *
 * **No sidebar, and a nav of two.** A 232px column holding two links and a
 * name is an eighth of a laptop screen spent on navigation that never changes,
 * so the links sit in this bar instead. They were taken out once, when
 * **Candidates** had nowhere of its own to go and linked to the jobs list; it
 * came back with a page of every candidate across every opening (T37), which
 * is a question no opening's page can answer.
 *
 * The brand mark is also the way back to the jobs list, and the account lives
 * at the right-hand end, which is where every product with this shape puts it.
 */
export function TopBar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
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

        {/* Back now that Candidates is a destination of its own (T37): every
            candidate across every opening, which no opening's page can show. */}
        <nav aria-label="Main" className="ml-2 flex items-center gap-0.5 sm:ml-4">
          {[
            { to: paths.jobs, label: 'Jobs' },
            { to: paths.candidates, label: 'Candidates' },
          ].map(({ to, label }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  'rounded-control px-2.5 py-1.5 text-[13px] font-medium transition-colors touch:min-h-11 touch:py-3',
                  isActive
                    ? 'bg-surface text-ink shadow-xs'
                    : 'text-ink-muted hover:bg-surface-hover hover:text-ink',
                )
              }
            >
              {label}
            </NavLink>
          ))}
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
                {/* Only for an owner (D19) — anybody else would be sent back
                    to the jobs list. In the menu rather than beside Jobs and
                    Candidates: a third link does not fit a 360px bar, and the
                    owner's view is a place visited, not worked in. */}
                {user.isOwner && (
                  <button
                    type="button"
                    role="menuitem"
                    className={MENU_ITEM}
                    onClick={open(paths.admin, close)}
                  >
                    <ChartColumn size={15} strokeWidth={1.75} /> Admin
                  </button>
                )}
                <button
                  type="button"
                  role="menuitem"
                  className={MENU_ITEM}
                  onClick={open(paths.profile, close)}
                >
                  <UserCog size={15} strokeWidth={1.75} /> Profile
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
