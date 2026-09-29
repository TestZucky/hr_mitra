import { useEffect, useRef, useState } from 'react';
import type { CallPhase } from './useInterviewCall';

/**
 * Three camera photos during a call (2026-09-29), so the hiring team can see
 * who they spoke to: soon after it is live, at a random moment in the middle,
 * and as it closes. **Optional**: no camera, or one turned down, and the call
 * goes on exactly as before; the HR is told the camera was off.
 *
 * Its own hook, apart from the call: the camera is not part of the audio
 * path, and nothing here can stop or slow the interview. A photo that fails
 * to send is simply not there.
 */

// After the call goes live: long enough for the candidate to be settled in
// frame, well before the first question is answered.
const FIRST_AFTER_MS = 5_000;
// The middle one, at a moment the candidate cannot know in advance.
const MIDDLE_FROM_MS = 60_000;
const MIDDLE_TO_MS = 180_000;
const WIDTH = 480;
const QUALITY = 0.7;

type SendPhoto = (photo: Blob) => Promise<void>;

async function openCamera(): Promise<MediaStream | null> {
  try {
    return await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
    });
  } catch {
    return null;
  }
}

/** One frame of `video` as a small JPEG, or null before it has a picture. */
export function frameOf(video: HTMLVideoElement): Promise<Blob | null> {
  if (!video.videoWidth) return Promise.resolve(null);
  const width = Math.min(WIDTH, video.videoWidth);
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = Math.round((video.videoHeight * width) / video.videoWidth);
  canvas.getContext('2d')?.drawImage(video, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', QUALITY));
}

/** The camera for a call in `phase`, taking its photos; the stream, for the
 * candidate to see themselves, or null when there is no camera. */
export function useCallPhotos(phase: CallPhase, send: SendPhoto): MediaStream | null {
  const [camera, setCamera] = useState<MediaStream | null>(null);
  const video = useRef<HTMLVideoElement | null>(null);
  const asked = useRef(false);
  const onCall = phase === 'live' || phase === 'closing';

  const take = () => {
    const current = video.current;
    if (!current) return;
    void frameOf(current).then((photo) => (photo ? send(photo).catch(() => {}) : undefined));
  };

  // Asked for once, when the call is live: the microphone comes first, and a
  // camera turned down must not be what stops the call connecting.
  useEffect(() => {
    if (phase !== 'live' || asked.current) return;
    asked.current = true;
    let cancelled = false;
    void openCamera().then((stream) => {
      if (!stream) return;
      if (cancelled) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      const element = document.createElement('video');
      element.muted = true;
      element.playsInline = true;
      element.srcObject = stream;
      void element.play().catch(() => {});
      video.current = element;
      setCamera(stream);
    });
    return () => {
      cancelled = true;
    };
  }, [phase]);

  // The first and the middle photo, once there is a camera.
  useEffect(() => {
    if (!camera) return;
    const middle = MIDDLE_FROM_MS + Math.random() * (MIDDLE_TO_MS - MIDDLE_FROM_MS);
    const timers = [window.setTimeout(take, FIRST_AFTER_MS), window.setTimeout(take, middle)];
    return () => timers.forEach((timer) => window.clearTimeout(timer));
    // Scheduled once per camera; `take` reads the refs it needs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camera]);

  // The last one as the call closes, then the camera goes off.
  useEffect(() => {
    if (phase === 'closing') take();
    if (!onCall) camera?.getTracks().forEach((track) => track.stop());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase]);

  // Off when the page leaves the call, however it does.
  useEffect(() => () => camera?.getTracks().forEach((track) => track.stop()), [camera]);

  return onCall ? camera : null;
}
