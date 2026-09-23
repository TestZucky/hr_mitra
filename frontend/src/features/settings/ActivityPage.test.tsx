import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { AuditEntry } from '@/types';
import { ActivityPage } from './ActivityPage';

/**
 * Your account activity (T20a.3).
 *
 * Two things earn a test. The page has to **read as the reader's own history**
 * rather than as a report about somebody — `application.cv_downloaded` is not a
 * sentence, and the entries that were *not* the reader are the ones the page
 * exists for. And an action a newer server invents has to **still appear**: a
 * trail whose job is to be complete cannot drop the line it does not recognise.
 */

const { fetchAuditLog } = vi.hoisted(() => ({ fetchAuditLog: vi.fn() }));
vi.mock('./api', () => ({ fetchAuditLog }));

function entry(overrides: Partial<AuditEntry> = {}): AuditEntry {
  return {
    id: 1,
    action: 'auth.signed_in',
    entityType: null,
    entityId: null,
    ipAddress: '203.0.113.7',
    createdAt: '2026-09-22T10:00:00Z',
    ...overrides,
  };
}

function renderPage() {
  render(
    <MemoryRouter>
      <ActivityPage />
    </MemoryRouter>,
  );
}

afterEach(() => fetchAuditLog.mockReset());

describe('ActivityPage', () => {
  it('writes each entry as something the reader did', async () => {
    fetchAuditLog.mockResolvedValue({
      items: [
        entry({ id: 3, action: 'application.rejected', entityType: 'application', entityId: 'a1' }),
        entry({ id: 2, action: 'job.created', entityType: 'job', entityId: 'j1' }),
        entry({ id: 1 }),
      ],
      nextCursor: null,
    });

    renderPage();

    expect(await screen.findByText('You rejected a candidate')).toBeVisible();
    expect(screen.getByText('You created an opening')).toBeVisible();
    expect(screen.getByText('You signed in')).toBeVisible();
    // Where it happened from, which is most of how somebody decides whether an
    // entry was them.
    expect(screen.getAllByText('203.0.113.7').length).toBe(3);
  });

  it('does not say "you" about the entries that may not have been', async () => {
    fetchAuditLog.mockResolvedValue({
      items: [
        entry({ id: 2, action: 'auth.sign_in_failed' }),
        entry({ id: 1, action: 'auth.signup_duplicate' }),
      ],
      nextCursor: null,
    });

    renderPage();

    // These are the reason the page exists, and claiming the reader did them
    // would be the page saying the opposite of what it is for.
    expect(await screen.findByText('A sign-in was refused')).toBeVisible();
    expect(screen.getByText('Somebody tried to sign up with your email address')).toBeVisible();
  });

  it('shows an action it has no sentence for rather than dropping the line', async () => {
    fetchAuditLog.mockResolvedValue({
      items: [entry({ action: 'job.reposted' })],
      nextCursor: null,
    });

    renderPage();

    // A newer server writing an action this build has never heard of. The
    // trail's whole job is to be complete — a raw string somebody can search
    // for beats a line that is not there.
    expect(await screen.findByText('job.reposted')).toBeVisible();
  });

  it('links an entry to the thing it was about', async () => {
    fetchAuditLog.mockResolvedValue({
      items: [
        entry({
          id: 2,
          action: 'application.shortlisted',
          entityType: 'application',
          entityId: 'a1',
        }),
        entry({ id: 1, action: 'auth.signed_in' }),
      ],
      nextCursor: null,
    });

    renderPage();

    const moved = (await screen.findByText('You moved a candidate to interview')).closest('div')
      ?.parentElement as HTMLElement;
    expect(within(moved).getByRole('link')).toHaveAttribute('href', '/applications/a1');
    // A sign-in was not done *to* anything, so there is nothing to open. (The
    // header's own back link is not one of these.)
    expect(screen.getAllByRole('link', { name: 'Open what this was about' })).toHaveLength(1);
  });

  it('asks the server for the part of the product that was chosen', async () => {
    fetchAuditLog.mockResolvedValue({ items: [entry()], nextCursor: null });

    renderPage();
    await screen.findByText('You signed in');
    await userEvent.click(screen.getByRole('button', { name: 'Candidates' }));

    // Narrowed by the server, like every other list here: filtering the page
    // in hand would lie about everything past it.
    await vi.waitFor(() =>
      expect(fetchAuditLog).toHaveBeenLastCalledWith(
        expect.objectContaining({ category: 'application' }),
        expect.any(AbortSignal),
      ),
    );
  });

  it('asks for the last thirty days by default, and for all of it when asked', async () => {
    fetchAuditLog.mockResolvedValue({ items: [entry()], nextCursor: null });

    renderPage();
    await screen.findByText('You signed in');

    // A history that opened on "all time" would fetch a year to show a week.
    expect(fetchAuditLog).toHaveBeenLastCalledWith(
      expect.objectContaining({ since: expect.any(String) }),
      expect.any(AbortSignal),
    );

    await userEvent.selectOptions(screen.getByLabelText('How far back to look'), '');

    await vi.waitFor(() =>
      expect(fetchAuditLog).toHaveBeenLastCalledWith(
        expect.objectContaining({ since: undefined }),
        expect.any(AbortSignal),
      ),
    );
  });

  it('says a quiet period is quiet rather than showing nothing at all', async () => {
    fetchAuditLog.mockResolvedValue({ items: [], nextCursor: null });

    renderPage();

    expect(await screen.findByText('Nothing in this period')).toBeVisible();
  });

  it('offers a retry when the history could not be read', async () => {
    fetchAuditLog.mockRejectedValue(
      new ApiError({ status: 0, code: 'NETWORK_FAILURE', message: 'Could not reach the server.' }),
    );

    renderPage();

    expect(await screen.findByText('Could not load your activity')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeVisible();
  });

  it('adds older entries beneath the ones already read', async () => {
    fetchAuditLog.mockResolvedValue({ items: [entry({ id: 2 })], nextCursor: 2 });

    renderPage();
    await screen.findByText('You signed in');

    fetchAuditLog.mockResolvedValue({
      items: [entry({ id: 1, action: 'auth.signed_up' })],
      nextCursor: null,
    });
    await userEvent.click(screen.getByRole('button', { name: 'Show older activity' }));

    expect(await screen.findByText('You created this account')).toBeVisible();
    expect(screen.getByText('You signed in')).toBeVisible();
    expect(fetchAuditLog).toHaveBeenLastCalledWith(expect.objectContaining({ cursor: 2 }));
  });
});
