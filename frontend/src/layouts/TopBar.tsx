import {
  ChartColumn,
  ChevronDown,
  Compass,
  FileX,
  Flag,
  KeyRound,
  LifeBuoy,
  LogOut,
  Menu as MenuIcon,
  UserCog,
  X,
} from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { ConfirmDialog } from '@/components/ui/ConfirmDialog';
import { Dialog } from '@/components/ui/Dialog';
import { MENU_ITEM, Menu, MenuSeparator } from '@/components/ui/Menu';
import { useAuth } from '@/features/auth/useAuth';
import { ReportDialog } from '@/features/feedback/ReportButton';
import { openTutorial } from '@/features/tutorial/tutorialStorage';
import { cn } from '@/lib/cn';
import { getInitials } from '@/lib/format';
import { paths } from '@/routes/paths';
import { MainNav } from './Sidebar';

/**
 * Whose account this is, at the top right of every signed-in page.
 *
 * **On a desktop that is all it holds**: the brand and the places are in the
 * sidebar. Below `lg` the sidebar is gone, and this bar holds a menu button
 * that opens the same list as a drawer, and the brand as the way home. A row
 * of tabs here fitted three places on a phone and would not fit a fourth.
 */
/** `?report=problem`, the link the emails carry (`backend/app/core/mailer.py`). */
const REPORT_PARAM = 'report';
const REPORT_VALUE = 'problem';

export function TopBar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [confirmingSignOut, setConfirmingSignOut] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [reporting, setReporting] = useState(false);
  const [searchParams, setSearchParams] = useSearchParams();
  const reportAsked = searchParams.get(REPORT_PARAM) === REPORT_VALUE;

  // "Report a problem" in an email lands here with the flag in the address:
  // the same dialog the menu opens, and closing it takes the flag away.
  const closeReport = () => {
    setReporting(false);
    if (reportAsked) {
      setSearchParams(
        (current) => {
          current.delete(REPORT_PARAM);
          return current;
        },
        { replace: true },
      );
    }
  };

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
    <header className="sticky top-0 z-20 border-b border-line/70 bg-surface-sunken lg:border-transparent lg:bg-canvas/90 lg:backdrop-blur">
      <div className="flex h-14 items-center gap-2 px-4 sm:px-6 lg:h-16 lg:px-10">
        <button
          type="button"
          aria-label="Open menu"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen(true)}
          className="-ml-1.5 flex size-9 shrink-0 cursor-pointer items-center justify-center rounded-control text-ink-muted transition-colors hover:bg-surface-hover hover:text-ink lg:hidden touch:size-11"
        >
          <MenuIcon size={20} strokeWidth={1.75} aria-hidden />
        </button>

        {/* Not a link to the landing page: inside the product, home is the
            overview, and a brand mark that signs you out of context is a trap
            somebody only falls into once. */}
        <Link
          to={paths.overview}
          aria-label="HR Mitra, go to overview"
          className="shrink-0 lg:hidden"
        >
          <BrandMark />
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
                {/* The name labels the button on a phone too, read from it
                    rather than shown, since a phone's bar has room for the
                    menu, the brand and an avatar and not much else. */}
                <span className="sr-only">{user.name}</span>
                <span
                  aria-hidden="true"
                  className="hidden max-w-[160px] min-w-0 truncate text-[13px] font-medium text-ink md:block"
                >
                  {user.name}
                </span>
                <ChevronDown
                  size={14}
                  strokeWidth={1.75}
                  className="shrink-0 text-ink-subtle max-sm:hidden"
                />
              </button>
            )}
          >
            {(close) => (
              <>
                {/* The company, or the address when there is none, the one
                    thing the trigger no longer has room to show, and what
                    tells two accounts apart. */}
                <div className="px-2.5 pt-1.5 pb-2 text-[12px] text-ink-muted">
                  {user.companyName ?? user.email}
                </div>
                <MenuSeparator />
                {/* Only for an owner (D19), anybody else would be sent back
                    to the jobs list. In the account menu rather than beside
                    Jobs and Candidates: the owner's view is a place visited,
                    not worked in. */}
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
                  className={MENU_ITEM}
                  onClick={() => {
                    close();
                    setReporting(true);
                  }}
                >
                  <Flag size={15} strokeWidth={1.75} /> Report a problem
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className={MENU_ITEM}
                  onClick={open(paths.contact, close)}
                >
                  <LifeBuoy size={15} strokeWidth={1.75} /> Contact us
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className={MENU_ITEM}
                  onClick={() => {
                    close();
                    openTutorial();
                  }}
                >
                  <Compass size={15} strokeWidth={1.75} /> Take the tour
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

      {/* The sidebar's list, for the widths that have no sidebar. A native
          dialog, so focus is trapped in it, Esc closes it and the page behind
          cannot be tapped. */}
      <Dialog
        open={menuOpen}
        onClose={() => setMenuOpen(false)}
        aria-label="Menu"
        className="inset-y-0 left-0 h-dvh w-[min(82vw,280px)] flex-col border-r border-line/70 bg-surface-sunken p-0 open:flex motion-safe:open:animate-slide-in-left lg:hidden"
      >
        <div className="flex h-14 items-center justify-between px-5">
          <Link
            to={paths.overview}
            onClick={() => setMenuOpen(false)}
            aria-label="HR Mitra, go to overview"
          >
            <BrandMark />
          </Link>
          <button
            type="button"
            aria-label="Close menu"
            onClick={() => setMenuOpen(false)}
            className="-mr-1.5 flex size-9 cursor-pointer items-center justify-center rounded-control text-ink-muted hover:bg-surface-hover hover:text-ink touch:size-11"
          >
            <X size={18} strokeWidth={1.75} aria-hidden />
          </button>
        </div>
        <MainNav onNavigate={() => setMenuOpen(false)} />
      </Dialog>

      {(reporting || reportAsked) && <ReportDialog topic="GENERAL" onClose={closeReport} />}

      <ConfirmDialog
        open={confirmingSignOut}
        title="Sign out?"
        confirmLabel={signingOut ? 'Signing out…' : 'Sign out'}
        busy={signingOut}
        onConfirm={signOut}
        onCancel={() => setConfirmingSignOut(false)}
        points={[
          { icon: KeyRound, text: 'You need your email and password to get back in.' },
          { icon: FileX, text: 'Anything not saved is lost.' },
        ]}
      />
    </header>
  );
}
