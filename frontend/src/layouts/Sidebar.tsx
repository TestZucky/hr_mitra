import type { LucideIcon } from 'lucide-react';
import { Link, NavLink } from 'react-router';
import { BrandMark } from '@/components/ui/BrandMark';
import { cn } from '@/lib/cn';
import { paths } from '@/routes/paths';
import { MAIN_NAV } from './nav';

/**
 * The desktop shell's navigation: the three places, and nothing else.
 *
 * **No Profile or Admin at the foot.** Both are in the account menu at the top
 * right, and two ways to the same page were one more thing to scan past.
 *
 * **Only from `lg`.** Below it a 232px column is a third of the screen, so the
 * same list opens as a drawer from the top bar's menu button instead.
 */
export function Sidebar() {
  return (
    <aside className="sticky top-0 flex h-dvh w-[232px] shrink-0 flex-col border-r border-line/70 bg-surface-sunken max-lg:hidden">
      <div className="flex h-16 items-center px-5">
        <Link to={paths.overview} aria-label="HR Mitra, go to overview">
          <BrandMark />
        </Link>
      </div>

      <MainNav />
    </aside>
  );
}

/**
 * The places, as a column of links: the sidebar's on a desktop, and the same
 * list in the phone's menu drawer, so the two can never differ. `onNavigate`
 * lets the drawer close once a place is chosen.
 */
export function MainNav({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav aria-label="Main" className="flex flex-col gap-0.5 px-3 pt-2">
      {MAIN_NAV.map((item) => (
        <SidebarLink key={item.to} {...item} onNavigate={onNavigate} />
      ))}
    </nav>
  );
}

function SidebarLink({
  to,
  label,
  icon: Icon,
  onNavigate,
}: {
  to: string;
  label: string;
  icon: LucideIcon;
  onNavigate?: () => void;
}) {
  return (
    <NavLink
      to={to}
      onClick={onNavigate}
      className={({ isActive }) =>
        cn(
          'flex items-center gap-2.5 rounded-control px-3 py-2 text-[13.5px] font-medium transition-colors touch:min-h-11',
          isActive
            ? 'bg-primary-tint text-primary'
            : 'text-ink-muted hover:bg-surface-hover hover:text-ink',
        )
      }
    >
      <Icon size={16} strokeWidth={1.75} aria-hidden />
      {label}
    </NavLink>
  );
}
