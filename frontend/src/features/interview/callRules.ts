/**
 * What the page reads off the call (D21), kept apart from WebRTC so it can be
 * tested.
 */

/** Recording formats in the order they are tried. Chrome and Firefox record
 * Opus in WebM; Safari records AAC in MP4. All three are small at voice bitrates. */
const RECORDING_TYPES = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'];

/** A voice bitrate: ten minutes is about two megabytes. */
export const RECORDING_BITS_PER_SECOND = 24_000;

export function recordingType(isSupported: (type: string) => boolean): string | undefined {
  return RECORDING_TYPES.find((type) => isSupported(type));
}

/** How a call ends for the page: **completed** sends the recording;
 * **paused** sends nothing and leaves the link working. */
export type Ending = 'completed' | 'paused';

/** Who is speaking, from the call's transcript. */
export type Speaker = 'agent' | 'candidate';

/** A transcript event as the call's data channel carries it. */
export interface CallEvent {
  type: string;
  delta?: string;
}

// A new line of hers once she has been quiet this long, in milliseconds.
const NEW_LINE_MS = 1_500;

/**
 * What the page reads off the call (D21), from the call's own events: both
 * sides' words as they are said, and the end of the session. Only reads:
 * the page sends the call nothing, and the server, on its own line into it,
 * starts the greeting and ends the session (2026-10-03).
 */
export class CallWatch {
  /** Set once the session has ended: the server ends it after her goodbye
   * or at the time limit, so the recording is sent; the server says if the
   * candidate asked to talk later instead. */
  ending: Ending | null = null;
  /** What she is saying now, shown as a caption. */
  caption = '';
  private last: Speaker | null = null;
  private herLastAt = 0;

  /** One event, `now` in milliseconds. Returns who is speaking, if it says. */
  heard(event: CallEvent, now: number): Speaker | null {
    if (event.type === 'session.output_transcript.delta') {
      if (this.last !== 'agent' || now - this.herLastAt > NEW_LINE_MS) this.caption = '';
      this.caption += event.delta ?? '';
      this.herLastAt = now;
      this.last = 'agent';
      return 'agent';
    }
    if (event.type === 'session.input_transcript.delta') {
      this.last = 'candidate';
      return 'candidate';
    }
    if (event.type === 'session.closed') this.ending = 'completed';
    return null;
  }
}

/** "4:05", minutes and seconds, as a countdown reads. */
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
}
