import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { fireEvent } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Job } from '@/types';
import { MatchBarFilter } from './MatchBarFilter';

/**
 * The strictness bar beside an opening's list (T39.3).
 *
 * Worth protecting: the toggle only ever narrows the list, and moving the bar
 * saves it and hands the saved opening back — nothing here screens anybody
 * again, and the count shown is the opening's rather than the page's.
 */

const { changeMatchBar } = vi.hoisted(() => ({ changeMatchBar: vi.fn() }));
vi.mock('../api', () => ({ changeMatchBar }));

const JOB = { id: 'job-1', title: 'Backend Engineer', minMatchPercent: 60 } as Job;

afterEach(() => changeMatchBar.mockReset());

function renderFilter(overrides: Partial<Parameters<typeof MatchBarFilter>[0]> = {}) {
  const props = {
    job: JOB,
    meetingCount: 7,
    active: false,
    onToggle: vi.fn(),
    onChanged: vi.fn(),
    editable: true,
    ...overrides,
  };
  render(<MatchBarFilter {...props} />);
  return props;
}

describe('MatchBarFilter', () => {
  it('says the bar and how many meet it, and toggles the filter', async () => {
    const { onToggle } = renderFilter();

    const toggle = screen.getByRole('button', { name: /meets your 60% bar \(7\)/i });
    expect(toggle).toHaveAttribute('aria-pressed', 'false');

    await userEvent.click(toggle);

    expect(onToggle).toHaveBeenCalledWith(true);
  });

  it('saves a moved bar and hands back the saved opening', async () => {
    changeMatchBar.mockResolvedValue({ ...JOB, minMatchPercent: 75 });
    const { onChanged } = renderFilter();

    await userEvent.click(screen.getByRole('button', { name: /change bar/i }));
    fireEvent.change(screen.getByRole('slider', { name: 'Minimum match' }), {
      target: { value: '75' },
    });
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));

    await waitFor(() => expect(onChanged).toHaveBeenCalledWith({ ...JOB, minMatchPercent: 75 }));
    expect(changeMatchBar).toHaveBeenCalledWith('job-1', 75);
  });

  it('offers no way to move the bar on an opening that cannot change', () => {
    renderFilter({ editable: false });

    expect(screen.queryByRole('button', { name: /change bar/i })).not.toBeInTheDocument();
  });
});
