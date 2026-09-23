import { act, renderHook, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { Job } from '@/types';
import { SEARCH_DEBOUNCE_MS, useJobList } from './useJobList';

/**
 * The list's data, which is where every decision on this screen lives: when to
 * ask, what to throw away when the question changes, and what to keep when a
 * page fails.
 *
 * `fetchJobs` is stubbed rather than `fetch`, because what is under test is the
 * sequencing, and going through the client would only add its own behaviour —
 * which has its own tests.
 */

const { fetchJobs } = vi.hoisted(() => ({ fetchJobs: vi.fn() }));
vi.mock('./api', () => ({ fetchJobs }));

function job(id: string): Job {
  return {
    id,
    title: `Job ${id}`,
    description: '',
    department: null,
    location: null,
    salaryMinLpa: null,
    salaryMaxLpa: null,
    experience: null,
    noticePeriod: null,
    jdFileName: null,
    status: 'OPEN',
    requirementsStatus: 'PENDING',
    archivedAt: null,
  };
}

function page(ids: string[], nextCursor: string | null = null) {
  return { items: ids.map(job), nextCursor };
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  fetchJobs.mockResolvedValue(page([]));
});

afterEach(() => {
  vi.useRealTimers();
  fetchJobs.mockReset();
});

describe('useJobList', () => {
  it('asks for the first page straight away, with no filter', async () => {
    fetchJobs.mockResolvedValue(page(['a', 'b']));

    const { result } = renderHook(() => useJobList('', undefined));

    expect(result.current.status).toBe('loading');
    await waitFor(() => expect(result.current.status).toBe('ready'));
    expect(result.current.jobs.map((found) => found.id)).toEqual(['a', 'b']);
    // No empty `search` and no `status`: "everything" is not a filter value.
    expect(fetchJobs).toHaveBeenCalledWith(
      { search: '', status: undefined, archived: false },
      expect.anything(),
    );
  });

  it('sends the status the API understands when one is chosen', async () => {
    renderHook(() => useJobList('', 'DRAFT'));

    await waitFor(() => expect(fetchJobs).toHaveBeenCalled());
    expect(fetchJobs).toHaveBeenCalledWith(
      { search: '', status: 'DRAFT', archived: false },
      expect.anything(),
    );
  });

  it('does not ask again for every keystroke', async () => {
    const { rerender } = renderHook(({ search }) => useJobList(search, undefined), {
      initialProps: { search: '' },
    });
    await waitFor(() => expect(fetchJobs).toHaveBeenCalledTimes(1));

    rerender({ search: 's' });
    rerender({ search: 'se' });
    rerender({ search: 'sen' });
    rerender({ search: 'senior' });

    // Still only the first load: nothing has settled yet.
    expect(fetchJobs).toHaveBeenCalledTimes(1);

    await act(async () => {
      vi.advanceTimersByTime(SEARCH_DEBOUNCE_MS);
    });

    // One request for the word, not one per letter — and it is the whole word,
    // so the answer cannot be for "sen" arriving after the answer for "senior".
    await waitFor(() => expect(fetchJobs).toHaveBeenCalledTimes(2));
    expect(fetchJobs).toHaveBeenLastCalledWith(
      { search: 'senior', status: undefined, archived: false },
      expect.anything(),
    );
  });

  it('throws the old rows away when the filter changes', async () => {
    fetchJobs.mockResolvedValueOnce(page(['a', 'b']));
    const { result, rerender } = renderHook(
      ({ status }: { status: 'OPEN' | 'DRAFT' }) => useJobList('', status),
      { initialProps: { status: 'OPEN' as 'OPEN' | 'DRAFT' } },
    );
    await waitFor(() => expect(result.current.jobs).toHaveLength(2));

    // Never resolves, so the hook stays in the state it enters.
    fetchJobs.mockImplementationOnce(() => new Promise(() => {}));
    rerender({ status: 'DRAFT' });

    // Showing the open jobs under the "Draft" tab would be showing results that
    // do not match the filter.
    await waitFor(() => expect(result.current.status).toBe('loading'));
    expect(result.current.jobs).toEqual([]);
  });

  it('appends the next page rather than replacing the list', async () => {
    fetchJobs.mockResolvedValueOnce(page(['a', 'b'], 'cursor-b'));
    const { result } = renderHook(() => useJobList('', undefined));
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    fetchJobs.mockResolvedValueOnce(page(['c'], null));
    act(() => result.current.loadMore());

    await waitFor(() => expect(result.current.jobs).toHaveLength(3));
    expect(result.current.jobs.map((found) => found.id)).toEqual(['a', 'b', 'c']);
    // The cursor is the previous page's, and the filter travels with it.
    expect(fetchJobs).toHaveBeenLastCalledWith({
      search: '',
      status: undefined,
      archived: false,
      cursor: 'cursor-b',
    });
    expect(result.current.hasMore).toBe(false);
  });

  it('keeps the rows on screen when a further page fails', async () => {
    fetchJobs.mockResolvedValueOnce(page(['a', 'b'], 'cursor-b'));
    const { result } = renderHook(() => useJobList('', undefined));
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    fetchJobs.mockRejectedValueOnce(
      new ApiError({ status: 503, code: 'SERVICE_UNAVAILABLE', message: 'Temporarily down.' }),
    );
    act(() => result.current.loadMore());

    await waitFor(() => expect(result.current.error).not.toBeNull());
    // Failing to fetch page three is no reason to take pages one and two away.
    expect(result.current.jobs).toHaveLength(2);
  });

  it("reports a failed first page as an error with the server's message", async () => {
    fetchJobs.mockRejectedValueOnce(
      new ApiError({
        status: 503,
        code: 'SERVICE_UNAVAILABLE',
        message: 'Temporarily unavailable.',
        traceId: 'abc123',
      }),
    );

    const { result } = renderHook(() => useJobList('', undefined));

    await waitFor(() => expect(result.current.status).toBe('error'));
    expect(result.current.error?.message).toBe('Temporarily unavailable.');
    expect(result.current.error?.traceId).toBe('abc123');
    expect(result.current.jobs).toEqual([]);
  });

  it('asks the same question again on retry', async () => {
    fetchJobs.mockRejectedValueOnce(
      new ApiError({ status: 503, code: 'SERVICE_UNAVAILABLE', message: 'Down.' }),
    );
    const { result } = renderHook(() => useJobList('', undefined));
    await waitFor(() => expect(result.current.status).toBe('error'));

    fetchJobs.mockResolvedValueOnce(page(['a']));
    act(() => result.current.retry());

    await waitFor(() => expect(result.current.status).toBe('ready'));
    expect(result.current.jobs).toHaveLength(1);
  });

  it('abandons a request when the question changes under it', async () => {
    const { unmount } = renderHook(() => useJobList('', undefined));
    await waitFor(() => expect(fetchJobs).toHaveBeenCalled());

    const signal = fetchJobs.mock.calls[0][1] as AbortSignal;
    expect(signal.aborted).toBe(false);

    unmount();

    // Nothing is left running to set state on a hook that is gone.
    expect(signal.aborted).toBe(true);
  });
});
