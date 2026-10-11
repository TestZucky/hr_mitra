import { act, renderHook, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { Job } from '@/types';
import { useJob } from './useJob';

/**
 * One opening by id. The decision worth protecting here is the one the page
 * hangs off: **a 404 is not a failure**. It means the job is not the caller's
 * or never existed, and offering "try again" for it would ask the same question
 * and get the same answer.
 */

const { fetchJob } = vi.hoisted(() => ({ fetchJob: vi.fn() }));
vi.mock('./api', () => ({ fetchJob }));

const A_JOB: Job = {
  id: 'job-1',
  title: 'Senior Backend Engineer',
  description: 'Python and PostgreSQL.',
  department: 'Engineering',
  location: 'Pune',
  workMode: 'HYBRID',
  country: 'IN',
  currency: 'INR',
  unofferedCountry: null,
  salaryMin: 1800000,
  salaryMax: 2400000,
  salaryPeriod: 'YEAR',
  experience: '5 to 8 years',
  noticePeriod: '60 days',
  minMatchPercent: 60,
  maxHikePercent: 30,
  aiCallsEnabled: true,
  needsWorkRights: false,
  sponsorsVisa: false,
  jdFileName: null,
  status: 'OPEN',
  requirementsStatus: 'PENDING',
  reviewedAt: '2026-09-20T10:00:00Z',
  archivedAt: null,
};

function refused(status: number, code: string, message = 'Refused.') {
  return new ApiError({ status, code, message });
}

afterEach(() => fetchJob.mockReset());

describe('useJob', () => {
  it('fetches the job and reports it ready', async () => {
    fetchJob.mockResolvedValue(A_JOB);

    const { result } = renderHook(() => useJob('job-1'));

    expect(result.current.status).toBe('loading');
    await waitFor(() => expect(result.current.status).toBe('ready'));
    expect(result.current.job?.title).toBe('Senior Backend Engineer');
    expect(fetchJob).toHaveBeenCalledWith('job-1', expect.anything());
  });

  it('treats a 404 as missing rather than as an error', async () => {
    fetchJob.mockRejectedValue(refused(404, 'NOT_FOUND', 'No such job.'));

    const { result } = renderHook(() => useJob('job-gone'));

    await waitFor(() => expect(result.current.isMissing).toBe(true));
    expect(result.current.job).toBeNull();
  });

  it('reports anything else as an error worth retrying', async () => {
    fetchJob.mockRejectedValue(refused(503, 'SERVICE_UNAVAILABLE', 'Temporarily unavailable.'));

    const { result } = renderHook(() => useJob('job-1'));

    await waitFor(() => expect(result.current.status).toBe('error'));
    expect(result.current.isMissing).toBe(false);
    expect(result.current.error?.message).toBe('Temporarily unavailable.');
  });

  it('asks again on retry', async () => {
    fetchJob.mockRejectedValueOnce(refused(503, 'SERVICE_UNAVAILABLE'));
    const { result } = renderHook(() => useJob('job-1'));
    await waitFor(() => expect(result.current.status).toBe('error'));

    fetchJob.mockResolvedValueOnce(A_JOB);
    act(() => result.current.retry());

    await waitFor(() => expect(result.current.status).toBe('ready'));
    expect(result.current.job?.id).toBe('job-1');
  });

  it('goes back to loading when the id changes, rather than showing the old job', async () => {
    fetchJob.mockResolvedValueOnce(A_JOB);
    const { result, rerender } = renderHook(({ id }) => useJob(id), {
      initialProps: { id: 'job-1' },
    });
    await waitFor(() => expect(result.current.job?.id).toBe('job-1'));

    // Never resolves, so the hook stays where it lands.
    fetchJob.mockImplementationOnce(() => new Promise(() => {}));
    rerender({ id: 'job-2' });

    // Showing job-1's title under job-2's URL is worse than showing nothing.
    await waitFor(() => expect(result.current.status).toBe('loading'));
    expect(result.current.job).toBeNull();
  });

  it('abandons the request when the page is left', async () => {
    fetchJob.mockResolvedValue(A_JOB);
    const { unmount } = renderHook(() => useJob('job-1'));
    await waitFor(() => expect(fetchJob).toHaveBeenCalled());

    const signal = fetchJob.mock.calls[0][1] as AbortSignal;
    unmount();

    expect(signal.aborted).toBe(true);
  });
});
