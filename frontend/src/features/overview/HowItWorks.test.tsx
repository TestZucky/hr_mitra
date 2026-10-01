import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { stubLocalStorage } from '@/test/memoryStorage';
import { HowItWorks } from './HowItWorks';

/**
 * What it promises: the HR sees, before anything happens, that a candidate
 * who passes gets an AI interview call on their own, and can fold it away for
 * good on this device.
 */
describe('HowItWorks', () => {
  beforeEach(() => {
    stubLocalStorage();
  });

  afterEach(cleanup);

  it('shows the steps in order, and says which ones happen by themselves', () => {
    render(<HowItWorks />);

    const steps = screen
      .getAllByRole('listitem')
      .filter((item) => item.closest('ol') === item.parentElement);
    expect(steps.map((step) => step.querySelector('p')?.textContent)).toEqual([
      'Create an opening',
      'Upload CVs',
      'AI screens each CV',
      'AI interview call',
      'Result to you',
    ]);
    expect(screen.getAllByText('Automatic')).toHaveLength(3);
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
