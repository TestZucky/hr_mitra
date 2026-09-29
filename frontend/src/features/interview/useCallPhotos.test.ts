import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { firstPhoto, useCallPhotos } from './useCallPhotos';
import type { CallPhase } from './useInterviewCall';

/**
 * Photos during a call (2026-09-29). Worth protecting: after the first one
 * (taken on Start), one more in the middle and one as the call closes; the
 * camera goes off when the call does; and each photo is a small JPEG.
 */

const stop = vi.fn();
const camera = { getTracks: () => [{ stop }] } as unknown as MediaStream;
let quality: unknown;
let width = 0;

beforeEach(() => {
  vi.useFakeTimers();
  stop.mockReset();
  vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue(undefined);
  vi.spyOn(HTMLVideoElement.prototype, 'videoWidth', 'get').mockReturnValue(1280);
  vi.spyOn(HTMLVideoElement.prototype, 'videoHeight', 'get').mockReturnValue(720);
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (
    this: HTMLCanvasElement,
    callback,
    _type,
    q,
  ) {
    width = this.width;
    quality = q;
    callback(new Blob(['jpeg'], { type: 'image/jpeg' }));
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe('useCallPhotos', () => {
  it('takes the middle and the last photo, then turns the camera off', async () => {
    const send = vi.fn().mockResolvedValue(undefined);
    const { rerender } = renderHook(({ phase }) => useCallPhotos(phase, camera, send), {
      initialProps: { phase: 'connecting' as CallPhase },
    });

    rerender({ phase: 'live' });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(180_000);
    });
    expect(send).toHaveBeenCalledTimes(1);

    rerender({ phase: 'closing' });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(send).toHaveBeenCalledTimes(2);
    expect(stop).not.toHaveBeenCalled();

    rerender({ phase: 'sending' });
    expect(stop).toHaveBeenCalled();
  });

  it('keeps photos small: 320 pixels wide, modest quality', async () => {
    const photo = await firstPhoto(camera);

    expect(photo).toBeInstanceOf(Blob);
    expect(width).toBe(320);
    expect(quality).toBeLessThanOrEqual(0.6);
  });
});
