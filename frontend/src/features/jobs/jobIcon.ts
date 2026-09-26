import {
  Briefcase,
  Calculator,
  ChartColumn,
  Cloud,
  Code,
  Database,
  Handshake,
  Headphones,
  Lightbulb,
  Megaphone,
  Monitor,
  Palette,
  PenLine,
  ShieldCheck,
  Smartphone,
  Users,
  type LucideIcon,
} from 'lucide-react';

/**
 * A picture for an opening, from the words in its title.
 *
 * **Icons, not logos.** A Python or React logo would be somebody else's
 * trademark on our page, and a title rarely names one stack anyway; a pen
 * for a writer and brackets for a developer say the same thing and stay
 * crisp at any size.
 *
 * **First match wins, so the order is the rule.** "Data Engineer" is data
 * before it is engineering, and "Content Marketing" is writing before it is
 * marketing — the more specific kinds sit above the general ones.
 */
export interface JobIconKind {
  icon: LucideIcon;
  /** The tile behind it — one of the avatar tints, so no new colours. */
  tile: string;
}

const KINDS: [RegExp, JobIconKind][] = [
  [/writer|content|copy|editor|journalis/, { icon: PenLine, tile: 'bg-avatar-4' }],
  [/design|ui\b|ux\b|graphic|illustrat/, { icon: Palette, tile: 'bg-avatar-3' }],
  [/data engineer|database|dba|etl/, { icon: Database, tile: 'bg-avatar-2' }],
  [
    /data|analyst|analytics|scientist|machine learning|\bml\b|\bai\b/,
    { icon: ChartColumn, tile: 'bg-avatar-2' },
  ],
  [/devops|sre|cloud|infra|platform|site reliability/, { icon: Cloud, tile: 'bg-avatar-2' }],
  [/\bqa\b|test|quality/, { icon: ShieldCheck, tile: 'bg-avatar-5' }],
  [/android|ios|mobile|flutter/, { icon: Smartphone, tile: 'bg-avatar-1' }],
  [/frontend|front-end|front end|react|angular|vue|web/, { icon: Monitor, tile: 'bg-avatar-1' }],
  [
    /developer|engineer|backend|back-end|full stack|fullstack|python|java|golang|programmer|software/,
    { icon: Code, tile: 'bg-avatar-1' },
  ],
  [/product/, { icon: Lightbulb, tile: 'bg-avatar-4' }],
  [/marketing|seo|growth|brand|social media/, { icon: Megaphone, tile: 'bg-avatar-3' }],
  [/sales|business development|account executive|bdm?\b/, { icon: Handshake, tile: 'bg-avatar-5' }],
  [/\bhr\b|recruit|talent|people/, { icon: Users, tile: 'bg-avatar-3' }],
  [/financ|account|audit|tax|payroll/, { icon: Calculator, tile: 'bg-avatar-5' }],
  [/support|customer|service desk|helpdesk/, { icon: Headphones, tile: 'bg-avatar-4' }],
];

const ANY: JobIconKind = { icon: Briefcase, tile: 'bg-surface-active' };

export function jobIconFor(title: string): JobIconKind {
  const words = title.toLowerCase();
  return KINDS.find(([pattern]) => pattern.test(words))?.[1] ?? ANY;
}
