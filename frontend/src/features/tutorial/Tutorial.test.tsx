import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { act } from 'react';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it } from 'vitest';
import { stubLocalStorage } from '@/test/memoryStorage';
import { Tutorial } from './Tutorial';
import { hasSeenTutorial, markTutorialSeen, openTutorial } from './tutorialStorage';

/**
 * The first-run tour. Worth protecting: it shows once per device, skipping
 * counts as seen, and it can be opened again on purpose.
 */

beforeEach(() => {
  stubLocalStorage();
});

function renderTour() {
  render(
    <MemoryRouter>
      <Tutorial />
    </MemoryRouter>,
  );
}

describe('Tutorial', () => {
  it('shows on a device that has not seen it, and walks through to the end', async () => {
    renderTour();

    expect(screen.getByRole('heading', { name: 'Welcome to HR Mitra' })).toBeVisible();
    for (let step = 0; step < 4; step += 1) {
      await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    }
    expect(screen.getByRole('heading', { name: '4. You decide' })).toBeVisible();

    await userEvent.click(screen.getByRole('button', { name: 'Get started' }));

    expect(screen.queryByRole('heading', { name: '4. You decide' })).toBeNull();
    expect(hasSeenTutorial()).toBe(true);
  });

  it('remembers a skip, so it does not come back on this device', async () => {
    renderTour();

    await userEvent.click(screen.getByRole('button', { name: 'Skip' }));

    expect(hasSeenTutorial()).toBe(true);
    expect(screen.queryByRole('heading', { name: 'Welcome to HR Mitra' })).toBeNull();
  });

  it('stays away once seen, and opens again from "Take the tour"', () => {
    markTutorialSeen();
    renderTour();
    expect(screen.queryByRole('heading', { name: 'Welcome to HR Mitra' })).toBeNull();

    act(() => openTutorial());

    expect(screen.getByRole('heading', { name: 'Welcome to HR Mitra' })).toBeVisible();
  });
});
