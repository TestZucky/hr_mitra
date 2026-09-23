import { Check, Circle } from 'lucide-react';
import { cn } from '@/lib/cn';

interface PasswordRulesProps {
  /** The labels from `GET /auth/password-rules`, in the order they are read. */
  rules: string[];
  password: string;
  /** Rules are grey until the first keystroke: a list of five red crosses is
   * what an empty field would otherwise greet somebody with. */
  started: boolean;
}

/**
 * The password rules, ticking off as they are met.
 *
 * **Shown up front, not revealed by a refusal.** "At least 8 characters.
 * Longer is better than complicated." was one sentence that only described one
 * of the rules; everything else was found out by being refused, one attempt at
 * a time. This is the whole list from the moment the field appears, and each
 * line answers itself as the person types.
 *
 * `aria-live="polite"` so a screen reader hears a rule being satisfied rather
 * than having to go back and re-read the list — and polite, not assertive,
 * because it must not interrupt typing.
 */
export function PasswordRules({ rules, password, started }: PasswordRulesProps) {
  if (rules.length === 0) return null;

  return (
    <ul aria-live="polite" className="mt-2.5 grid gap-1">
      {rules.map((rule) => {
        // The server owns the rules; this only has to say whether each one
        // looks satisfied, and it is the server's answer that decides.
        const met = started && satisfies(rule, password);
        return (
          <li
            key={rule}
            className={cn(
              'flex items-center gap-1.5 text-[12px] transition-colors',
              met ? 'text-primary' : 'text-ink-muted',
            )}
          >
            {met ? (
              <Check size={13} strokeWidth={2.5} aria-hidden className="shrink-0" />
            ) : (
              <Circle size={13} strokeWidth={2} aria-hidden className="shrink-0 text-ink-faint" />
            )}
            {rule}
            <span className="sr-only">{met ? ' — done' : ' — not yet'}</span>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * Whether one rule, as the server words it, is satisfied.
 *
 * **Read off the label rather than hardcoded.** The server sends sentences,
 * not identifiers, so this matches on what each one is asking for — the number
 * in "At least 8 characters", the words "lowercase", "uppercase", "number",
 * "symbol". A rule this does not recognise is shown but never ticked, which is
 * the safe way to be wrong: the person still reads it, and the server still
 * decides.
 */
function satisfies(rule: string, password: string): boolean {
  const length = /at least (\d+) character/i.exec(rule);
  if (length) return password.length >= Number(length[1]);
  if (/lowercase/i.test(rule)) return /[a-z]/.test(password);
  if (/uppercase/i.test(rule)) return /[A-Z]/.test(password);
  if (/number|digit/i.test(rule)) return /\d/.test(password);
  if (/symbol|special/i.test(rule)) return /[^\w\s]|_/.test(password);
  return false;
}
