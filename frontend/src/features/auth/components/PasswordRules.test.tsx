import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { PasswordRules } from './PasswordRules';

/**
 * The rules checklist.
 *
 * The labels are the server's — `GET /auth/password-rules` — so this reads
 * what each one is asking for rather than carrying its own copy of the policy.
 * A rule it does not recognise is shown and never ticked, which is the safe
 * way to be wrong: the person still reads it, and the server still decides.
 */

const RULES = [
  'At least 8 characters',
  'A lowercase letter (a-z)',
  'An uppercase letter (A-Z)',
  'A number (0-9)',
  'A symbol (!, @, #, …)',
];

function met(): string[] {
  return screen
    .getAllByRole('listitem')
    .filter((item) => item.textContent?.includes('— done'))
    .map((item) => item.textContent?.replace(' — done', '') ?? '');
}

describe('PasswordRules', () => {
  it('shows every rule up front rather than one refusal at a time', () => {
    render(<PasswordRules rules={RULES} password="" started={false} />);

    for (const rule of RULES) expect(screen.getByText(rule)).toBeInTheDocument();
  });

  it('ticks nothing before the first keystroke', () => {
    // A list of five crosses is not what an empty field should greet somebody
    // with.
    render(<PasswordRules rules={RULES} password="" started={false} />);

    expect(met()).toEqual([]);
  });

  it('ticks each rule as it is satisfied', () => {
    render(<PasswordRules rules={RULES} password="abcdefgh" started />);

    expect(met()).toEqual(['At least 8 characters', 'A lowercase letter (a-z)']);
  });

  it('ticks all of them for a password that satisfies all of them', () => {
    render(<PasswordRules rules={RULES} password="Str0ng-Enough" started />);

    expect(met()).toEqual(RULES);
  });

  it('shows a rule it cannot check, and never ticks it', () => {
    // The server owns the policy: a rule added there appears here immediately,
    // and claiming it is met when this cannot tell would be worse than not.
    render(<PasswordRules rules={['Not your name']} password="anything" started />);

    expect(screen.getByText('Not your name')).toBeInTheDocument();
    expect(met()).toEqual([]);
  });

  it('renders nothing at all when the rules could not be fetched', () => {
    // The form still works and the server still decides; what is lost is the
    // live ticks, and an empty list would be a heading with nothing under it.
    const { container } = render(<PasswordRules rules={[]} password="abc" started />);

    expect(container).toBeEmptyDOMElement();
  });
});
