import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { describe, expect, it } from 'vitest';
import { paths } from '@/routes/paths';
import { FirstRun } from './FirstRun';

/**
 * The screen an account sees exactly once.
 *
 * The thing worth protecting is the **handoff**: this screen exists to do the
 * first step rather than point at it, and that is only true if what somebody
 * types here arrives in the form. Break the navigation state and the screen
 * still looks right while quietly making people type the job description twice
 * — which is worse than the button it replaced.
 */

/** Stands in for the create form, showing what was handed to it. */
function CreateJobStub() {
  const location = useLocation();
  const handedOver = (location.state as { description?: string } | null)?.description;
  return <div>form got: {handedOver ?? '(nothing)'}</div>;
}

function renderFirstRun() {
  render(
    <MemoryRouter initialEntries={[paths.jobs]}>
      <Routes>
        <Route path={paths.jobs} element={<FirstRun />} />
        <Route path={paths.createJob} element={<CreateJobStub />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('FirstRun', () => {
  it('carries the pasted description into the form', async () => {
    renderFirstRun();

    await userEvent.type(
      screen.getByLabelText(/paste the job description/i),
      'Python and Postgres',
    );
    await userEvent.click(screen.getByRole('button', { name: /continue/i }));

    // The whole point of taking the JD here: nobody types it twice.
    expect(await screen.findByText(/form got: Python and Postgres/)).toBeVisible();
  });

  it('will not continue with nothing, or with only spaces', async () => {
    renderFirstRun();

    expect(screen.getByRole('button', { name: /continue/i })).toBeDisabled();

    await userEvent.type(screen.getByLabelText(/paste the job description/i), '   ');

    expect(screen.getByRole('button', { name: /continue/i })).toBeDisabled();
  });

  it('offers exactly one way out, to the form that takes a file', async () => {
    renderFirstRun();

    // One action and one escape hatch. A third choice on the screen where
    // somebody has not yet made the first is a choice nobody asked for.
    const links = screen.getAllByRole('link');
    expect(links).toHaveLength(1);

    await userEvent.click(links[0]);

    expect(await screen.findByText(/form got: \(nothing\)/)).toBeVisible();
  });

  it('keeps the example rows out of the accessible tree', () => {
    // They are three people who do not exist. Shown as a drawing of the
    // output, and read to nobody as though they were this account's.
    renderFirstRun();

    expect(screen.queryByText('Karan Mehta', { ignore: '[aria-hidden] *' })).toBeNull();
  });
});
