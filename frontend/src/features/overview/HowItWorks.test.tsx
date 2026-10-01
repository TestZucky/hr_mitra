import { cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { stubLocalStorage } from '@/test/memoryStorage';
import { HowItWorks } from './HowItWorks';

/**
 * What it promises: the HR sees, before anything happens, that screening
 * forks three ways and a pass is sent an AI interview call on its own, and can
 * fold it away for good on this device.
 */
describe('HowItWorks', () => {
  beforeEach(() => {
    stubLocalStorage();
  });

  afterEach(cleanup);

  it('draws the steps, then the three ways a screening can go', () => {
    render(<HowItWorks />);

    const steps = within(screen.getByRole('list', { name: 'Steps' })).getAllByRole('listitem');
    // The arrows are drawing, hidden from screen readers; the words are what is read.
    expect(steps.map((step) => step.textContent?.replace('→', ''))).toEqual([
      'Create an opening',
      'Add CVs',
      'AI screening',
    ]);
    const outcomes = within(screen.getByRole('list', { name: 'After screening' })).getAllByRole(
      'listitem',
    );
    expect(outcomes.map((outcome) => outcome.textContent?.replace(/\W*↓\W*/g, ' > '))).toEqual([
      'Pass > AI interview call > Result to you',
      'Review > Needs your input',
      'Reject > Ends here',
    ]);
  });

  it('stays folded once folded, on this device', async () => {
    render(<HowItWorks />);
    await userEvent.click(screen.getByRole('button', { name: /how hr mitra works/i }));
    expect(screen.queryByText('AI interview call')).not.toBeInTheDocument();

    cleanup();
    render(<HowItWorks />);

    expect(screen.queryByText('AI interview call')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /how hr mitra works/i })).toHaveAttribute(
      'aria-expanded',
      'false',
    );
  });
});
