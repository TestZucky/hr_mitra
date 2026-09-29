import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useCallPhotos } from './useCallPhotos';
import type { CallPhase } from './useInterviewCall';

/**
 * Photos during a call (2026-09-29). Worth protecting: three are taken (soon
 * after the call is live, in the middle, as it closes), the camera goes off
 * when the call does, and no camera means no photos and nothing else changes.
 */

const stop = vi.fn();
const stream = { getTracks: () => [{ stop }] } as unknown as MediaStream;

function withCamera(camera: MediaStream | null) {
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: {
      getUserMedia: camera
        ? vi.fn().mockResolvedValue(camera)
        : vi.fn().mockRejectedValue(new DOMException('denied', 'NotAllowedError')),
    },
  });
}

beforeEach(() => {
  vi.useFakeTimers();
  stop.mockReset();
  vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined);
  vi.spyOn(HTMLVideoElement.prototype, 'videoWidth', 'get').mockReturnValue(640);
  vi.spyOn(HTMLVideoElement.prototype, 'videoHeight', 'get').mockReturnValue(480);
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (callback) {
    callback(new Blob(['jpeg'], { type: 'image/jpeg' }));
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

async function settle() {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(0);
  });
}

describe('useCallPhotos', () => {
  it('takes three photos, and turns the camera off when the call ends', async () => {
    withCamera(stream);
    const send = vi.fn().mockResolvedValue(undefined);
    const { result, rerender } = renderHook(({ phase }) => useCallPhotos(phase, send), {
      initialProps: { phase: 'live' as CallPhase },
    });
    await settle();
    expect(result.current).toBe(stream);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(180_000);
    });
    expect(send).toHaveBeenCalledTimes(2);

    rerender({ phase: 'closing' });
    await settle();
    expect(send).toHaveBeenCalledTimes(3);
    expect(send.mock.calls[0][0]).toBeInstanceOf(Blob);

    rerender({ phase: 'sending' });
    await settle();
    expect(stop).toHaveBeenCalled();
    expect(result.current).toBeNull();
  });

  it('carries on without photos when the camera is turned down', async () => {
    withCamera(null);
    const send = vi.fn();
    const { result } = renderHook(() => useCallPhotos('live', send));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(200_000);
    });

    expect(result.current).toBeNull();
    expect(send).not.toHaveBeenCalled();
  });

  it('never asks for the camera before the call is live', async () => {
    withCamera(stream);
    renderHook(() => useCallPhotos('connecting', vi.fn()));
    await settle();

    expect(navigator.mediaDevices.getUserMedia).not.toHaveBeenCalled();
  });
});
