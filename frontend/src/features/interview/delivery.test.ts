import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api';
import { RETRY_DELAYS_MS, deliverRecording } from './delivery';

/**
 * A finished call's recording reaching the server. Worth protecting: a
 * failed send is tried again by itself, a copy stays in the browser until the
 * server has it, and "already completed" counts as sent.
 */

const { sendRecording, keepRecording, forgetRecording } = vi.hoisted(() => ({
  sendRecording: vi.fn(),
  keepRecording: vi.fn(),
  forgetRecording: vi.fn(),
}));
vi.mock('./api', () => ({ sendRecording }));
vi.mock('./keptRecording', () => ({ keepRecording, forgetRecording }));

const RECORDING = { call: new Blob(['c']), microphone: new Blob(['m']), questionMarks: [0] };
const OFFLINE = new ApiError({ status: 0, code: 'NETWORK_ERROR', message: 'offline' });
const noWait = () => Promise.resolve();

beforeEach(() => {
  sendRecording.mockReset();
  keepRecording.mockReset().mockResolvedValue(undefined);
  forgetRecording.mockReset().mockResolvedValue(undefined);
});

describe('deliverRecording', () => {
  it('keeps a copy, tries again by itself, and forgets the copy once sent', async () => {
    sendRecording.mockRejectedValueOnce(OFFLINE).mockResolvedValueOnce(undefined);

    await deliverRecording('a-token', RECORDING, noWait);

    expect(keepRecording).toHaveBeenCalledWith('a-token', RECORDING);
    expect(sendRecording).toHaveBeenCalledTimes(2);
    expect(forgetRecording).toHaveBeenCalledWith('a-token');
  });

  it('counts a call the server already completed as sent', async () => {
    sendRecording.mockRejectedValue(
      new ApiError({ status: 409, code: 'INTERVIEW_COMPLETED', message: 'done' }),
    );

    await deliverRecording('a-token', RECORDING, noWait);

    expect(sendRecording).toHaveBeenCalledTimes(1);
    expect(forgetRecording).toHaveBeenCalled();
  });

  it('gives up after its retries and keeps the copy for the next visit', async () => {
    sendRecording.mockRejectedValue(OFFLINE);

    await expect(deliverRecording('a-token', RECORDING, noWait)).rejects.toBe(OFFLINE);

    expect(sendRecording).toHaveBeenCalledTimes(RETRY_DELAYS_MS.length + 1);
    expect(forgetRecording).not.toHaveBeenCalled();
  });

  it('does not retry a refusal, and forgets what will never be taken', async () => {
    const expired = new ApiError({ status: 409, code: 'INTERVIEW_EXPIRED', message: 'expired' });
    sendRecording.mockRejectedValue(expired);

    await expect(deliverRecording('a-token', RECORDING, noWait)).rejects.toBe(expired);

    expect(sendRecording).toHaveBeenCalledTimes(1);
    expect(forgetRecording).toHaveBeenCalledWith('a-token');
  });
});
