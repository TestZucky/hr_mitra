import { BriefcaseBusiness, LayoutDashboard, Users, type LucideIcon } from 'lucide-react';
import { paths } from '@/routes/paths';

/** The product's three places, shared by the sidebar and the phone's top bar
 * so the two can never list different ones. */
export const MAIN_NAV: { to: string; label: string; icon: LucideIcon }[] = [
  { to: paths.overview, label: 'Overview', icon: LayoutDashboard },
  { to: paths.jobs, label: 'Jobs', icon: BriefcaseBusiness },
  { to: paths.candidates, label: 'Candidates', icon: Users },
];
