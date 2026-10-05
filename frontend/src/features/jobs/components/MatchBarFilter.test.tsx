import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { fireEvent } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Job } from '@/types';
import { MatchBarFilter } from './MatchBarFilter';

/**
 * The pass bar beside an opening's list (T39.3, D23).
 *
 * Worth protecting: it says where PASS starts, and moving the bar saves it
 * and hands the saved opening back, nothing here screens anybody again.
 */

const { changeMatchBar } = vi.hoisted(() => ({ changeMatchBar: vi.fn() }));
vi.mock('../api', () => ({ changeMatchBar }));

const JOB = { id: 'job-1', title: 'Backend Engineer', minMatchPercent: 60 } as Job;

afterEach(() => changeMatchBar.mockReset());

function renderFilter(overrides: Partial<Parameters<typeof MatchBarFilter>[0]> = {}) {
  const props = {
    job: JOB,
    onChanged: vi.fn(),
    editable: true,
    ...overrides,
  };
  render(<MatchBarFilter {...props} />);
  return props;
}

describe('MatchBarFilter', () => {
  it('says where PASS starts, and is not a filter to toggle', () => {
    renderFilter();

    expect(screen.getByText('Pass bar 60%')).toBeVisible();
    // The PASS tab is what "meets the bar" was: a second way to ask the same
    // thing would be two answers to keep in step.
    expect(screen.queryByRole('button', { name: /meets your/i })).not.toBeInTheDocument();
  });

  it('saves a moved bar and hands back the saved opening', async () => {
    changeMatchBar.mockResolvedValue({ ...JOB, minMatchPercent: 75 });
    const { onChanged } = renderFilter();

    await userEvent.click(screen.getByRole('button', { name: /change bar/i }));
    fireEvent.change(screen.getByRole('slider', { name: 'Minimum match' }), {
      target: { value: '75' },
    });
    // The bar sets how strict the AI phone screen is too.
    expect(screen.getByText('AI phone screens pass at 77.5 out of 100 or more.')).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    // Asks first, saying what the move does to the candidates already there.
    const confirm = screen.getByRole('dialog', { name: 'Raise the bar from 60% to 75%?' });
    expect(confirm).toHaveTextContent('Nobody moves back.');
    expect(changeMatchBar).not.toHaveBeenCalled();
    await userEvent.click(within(confirm).getByRole('button', { name: 'Raise the bar' }));

    await waitFor(() => expect(onChanged).toHaveBeenCalledWith({ ...JOB, minMatchPercent: 75 }));
    expect(changeMatchBar).toHaveBeenCalledWith('job-1', 75);
  });

  it('warns that a lower bar moves candidates on, and whether they get a call', async () => {
    renderFilter({ job: { ...JOB, aiCallsEnabled: false } });

    await userEvent.click(screen.getByRole('button', { name: /change bar/i }));
    fireEvent.change(screen.getByRole('slider', { name: 'Minimum match' }), {
      target: { value: '50' },
    });
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));

    const confirm = screen.getByRole('dialog', { name: 'Lower the bar from 60% to 50%?' });
    expect(confirm).toHaveTextContent('moves to the telephonic round');
    expect(confirm).toHaveTextContent('AI calls are off, so they wait for you to call them.');
  });

  it('offers no way to move the bar on an opening that cannot change', () => {
    renderFilter({ editable: false });

    expect(screen.queryByRole('button', { name: /change bar/i })).not.toBeInTheDocument();
  });
});
