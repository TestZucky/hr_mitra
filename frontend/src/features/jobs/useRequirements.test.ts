import { act, renderHook, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import type { JobRequirements, Requirement } from '@/types';
import { useRequirements } from './useRequirements';

/**
 * What an opening asks for, and saving a correction.
 *
 * The decision worth protecting is that a save writes back **what the server
 * answered**, not what was sent: the status is half of what the card shows, and
 * only the server knows it, a correction takes a job to READY however it got
 * there.
 */

const { fetchRequirements, saveRequirements } = vi.hoisted(() => ({
  fetchRequirements: vi.fn(),
  saveRequirements: vi.fn(),
}));
vi.mock('./api', () => ({ fetchRequirements, saveRequirements }));

const PYTHON: Requirement = {
  kind: 'SKILL',
  label: 'Python',
  necessity: 'REQUIRED',
  alternatives: [],
  minimumYears: null,
};

const GO: Requirement = { ...PYTHON, label: 'Go' };

const EXTRACTED: JobRequirements = { status: 'PENDING', requirements: [], profile: null };

afterEach(() => {
  fetchRequirements.mockReset();
  saveRequirements.mockReset();
});

describe('useRequirements', () => {
  it('reports the list and the status it arrived in', async () => {
    fetchRequirements.mockResolvedValue({ status: 'READY', requirements: [PYTHON] });

    const { result } = renderHook(() => useRequirements('job-1'));

    expect(result.current.status).toBe('loading');
    await waitFor(() => expect(result.current.status).toBe('ready'));
    expect(result.current.answer).toEqual({ status: 'READY', requirements: [PYTHON] });
  });

  it('asks nothing until there is an opening to ask about', async () => {
    // The candidate page calls this before the CV (and so its opening) has
    // loaded, and for a CV that matched no opening it never has one.
    fetchRequirements.mockResolvedValue({ status: 'READY', requirements: [PYTHON] });

    const { result, rerender } = renderHook(({ jobId }) => useRequirements(jobId), {
      initialProps: { jobId: '' },
    });

    expect(fetchRequirements).not.toHaveBeenCalled();
    expect(result.current.answer).toBeNull();

    rerender({ jobId: 'job-1' });
    await waitFor(() => expect(result.current.status).toBe('ready'));
    expect(fetchRequirements).toHaveBeenCalledWith('job-1', expect.any(AbortSignal));
  });

  it('keeps the answer the server sent after a save, not the list sent up', async () => {
    fetchRequirements.mockResolvedValue(EXTRACTED);
    // The server normalises and decides the status; a save that trusted its own
    // input would leave the card saying PENDING over a list somebody wrote.
    saveRequirements.mockResolvedValue({ status: 'READY', requirements: [GO] });

    const { result } = renderHook(() => useRequirements('job-1'));
    await waitFor(() => expect(result.current.status).toBe('ready'));
    await act(() => result.current.save([GO]));

    expect(saveRequirements).toHaveBeenCalledWith('job-1', [GO], undefined);
    expect(result.current.answer).toEqual({ status: 'READY', requirements: [GO] });
    // Still answering the same question, so the card does not flash back to
    // "loading" once a save lands.
    expect(result.current.status).toBe('ready');
    expect(result.current.saving).toBe(false);
  });

  it('leaves the list alone when a save is refused, and hands the failure on', async () => {
    fetchRequirements.mockResolvedValue({ status: 'READY', requirements: [PYTHON] });
    saveRequirements.mockRejectedValue(
      new ApiError({ status: 409, code: 'JOB_CLOSED', message: 'This job is closed.' }),
    );

    const { result } = renderHook(() => useRequirements('job-1'));
    await waitFor(() => expect(result.current.status).toBe('ready'));
    await expect(act(() => result.current.save([GO]))).rejects.toThrow('This job is closed.');

    expect(result.current.answer).toEqual({ status: 'READY', requirements: [PYTHON] });
    expect(result.current.saving).toBe(false);
  });

  it('reports a failed read as an error worth retrying', async () => {
    fetchRequirements.mockRejectedValue(
      new ApiError({ status: 0, code: 'UNEXPECTED', message: 'Something went wrong.' }),
    );

    const { result } = renderHook(() => useRequirements('job-1'));
    await waitFor(() => expect(result.current.status).toBe('error'));

    fetchRequirements.mockResolvedValue({ status: 'READY', requirements: [PYTHON] });
    act(() => result.current.retry());

    await waitFor(() => expect(result.current.status).toBe('ready'));
    expect(result.current.answer?.requirements).toEqual([PYTHON]);
  });

  it('asks again by itself while the description is still being read', async () => {
    // The review popup opens the moment an opening is created, before the
    // worker has finished (T36). It fills in on its own, without "loading"
    // flashing between polls.
    fetchRequirements
      .mockResolvedValueOnce(EXTRACTED)
      .mockResolvedValue({ status: 'READY', requirements: [PYTHON] });

    const { result } = renderHook(() => useRequirements('job-1'));
    await waitFor(() => expect(result.current.answer?.status).toBe('PENDING'));

    await waitFor(() => expect(result.current.answer?.status).toBe('READY'), { timeout: 4000 });
    expect(result.current.status).toBe('ready');
    expect(fetchRequirements).toHaveBeenCalledTimes(2);
  });
});
