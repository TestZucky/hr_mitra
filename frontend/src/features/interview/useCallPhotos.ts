import { useEffect, useRef } from 'react';
import type { CallPhase } from './useInterviewCall';

/**
 * Three camera photos per attempt (2026-09-29), so the hiring team can see who
 * they spoke to: the first as the attempt starts, one at a random moment in
 * the middle, and one as the call closes. **The camera is required**: the page
 * opens it on Start, and the server opens no call until the first photo is in.
 *
 * Small on purpose: 320 pixels wide at modest quality, about 10 KB each,
 * enough to know a face without costing a candidate on mobile data.
 */

const WIDTH = 320;
const QUALITY = 0.6;
// The middle one, at a moment the candidate cannot know in advance.
const MIDDLE_FROM_MS = 60_000;
const MIDDLE_TO_MS = 180_000;
// How long a camera may take to show its first picture.
const FIRST_FRAME_MS = 5_000;

/** The camera, or null when there is none or it was turned down. */
export async function openCamera(): Promise<MediaStream | null> {
  try {
    return await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
    });
  } catch {
    return null;
  }
}

export function stopCamera(camera: MediaStream | null): void {
  camera?.getTracks().forEach((track) => track.stop());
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

/** A playing, silent video of `camera`, to take frames from. */
function viewerOf(camera: MediaStream): HTMLVideoElement {
  const video = document.createElement('video');
  video.muted = true;
  video.playsInline = true;
  video.srcObject = camera;
  void video.play().catch(() => {});
  return video;
}

/** The first photo of an attempt, once the camera shows a picture. */
export async function firstPhoto(camera: MediaStream): Promise<Blob | null> {
  const video = viewerOf(camera);
  const until = Date.now() + FIRST_FRAME_MS;
  while (!video.videoWidth && Date.now() < until) {
    await new Promise((resolve) => window.setTimeout(resolve, 100));
  }
  return frameOf(video);
}

/** The middle and the last photo of a call in `phase`, from `camera`, which
 * is turned off once the call is over. A photo that fails to send is simply
 * not there: the first one already opened the call. */
export function useCallPhotos(
  phase: CallPhase,
  camera: MediaStream | null,
  send: (photo: Blob) => Promise<void>,
): void {
  const video = useRef<HTMLVideoElement | null>(null);
  const live = phase === 'live';
  const onCall = phase === 'connecting' || live || phase === 'closing';

  const take = () => {
    const current = video.current;
    if (!current) return;
    void frameOf(current).then((photo) => (photo ? send(photo).catch(() => {}) : undefined));
  };

  useEffect(() => {
    video.current = camera ? viewerOf(camera) : null;
  }, [camera]);

  // The middle one, timed from the moment the call is live.
  useEffect(() => {
    if (!live) return;
    const at = MIDDLE_FROM_MS + Math.random() * (MIDDLE_TO_MS - MIDDLE_FROM_MS);
    const timer = window.setTimeout(take, at);
    return () => window.clearTimeout(timer);
    // Once per live call; `take` reads the refs it needs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live]);

  // The last one as the call closes, then the camera goes off.
  useEffect(() => {
    if (phase === 'closing') take();
    if (!onCall) stopCamera(camera);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase]);

  // Off when the page leaves the call, however it does.
  useEffect(() => () => stopCamera(camera), [camera]);
}
