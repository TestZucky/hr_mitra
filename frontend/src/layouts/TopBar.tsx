import { ChevronDown, LogOut, UserCog } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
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
 * **There is no sidebar, and now no nav either.** The sidebar went first: a
 * 232px column holding two links and a name is an eighth of a laptop screen
 * spent on navigation that never changes. The two links followed, because
 * neither was a destination. **Jobs** was the page you were already on —
 * signing in lands there and every route falls back to it — and **Candidates**
 * had nowhere of its own to go, so it linked to the jobs list and was greyed
 * out until an opening existed. A nav item that takes you where you are is
 * furniture, and one that admits it cannot take you anywhere is worse.
 *
 * Candidates are browsed inside the opening they applied to, which is the only
 * place the question "which candidates?" has an answer. The brand mark is the
 * way back to the list, and the account lives at the right-hand end, which is
 * where every product with this shape puts it.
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
