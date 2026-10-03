/**
 * What the page reads off the call (D21), kept apart from WebRTC so it can be
 * tested.
 *
 * **Maya runs the call; the page only watches** (2026-10-01). She replies by
 * herself and asks our server for each question through her `next_question`
 * tool, which the server answers on its own line into the call. Until then the
 * page asked for every reply with the exact next line and read her words back
 * to move on, which asked a question again whenever she worded it her own way
 * or the candidate spoke over her, and left her no way to end the call. The
 * page now sends her nothing but the first "go", and reads the server's tags
 * on her replies to know which question she is on and how the call ends.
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

/** The server's tags on a reply it asked her for (`conductor.py`). */
/** An item of a reply, as the call reports it when the reply ends. */
export interface ReplyOutput {
  type: string;
  name?: string;
  arguments?: string;
}

export interface ReplyTags {
  question?: string;
  text?: string;
  ending?: string;
}

/**
 * What the page knows of the call, **from the server's tags only**: the AI
 * may call for the end of the call too early, or the server may move on
 * without her, so her own tool calls are not read.
 */
export class CallTracker {
  private markDue = false;
  private last = 0;
  /** When each question was put, in milliseconds into the recording. */
  readonly marks: number[] = [];
  /** The question being answered, by number from 1, and its words. */
  current: { number: number; of: number; text: string } | null = null;
  /** Set once the call is to end after the reply under way, and how. */
  ending: Ending | null = null;

  constructor(private readonly questionCount: number) {}

  /** A reply the server asked for has begun. */
  replying(tags: ReplyTags | undefined): void {
    const number = Number(tags?.question);
    // Asked again when it went unsaid: still the one question.
    if (Number.isInteger(number) && number > 0 && number !== this.current?.number) {
      this.current = { number, of: this.questionCount, text: tags?.text ?? '' };
      // An unanswered question gone back to before the closing (2026-10-03)
      // was put already: one mark per question, when it was first put.
      if (number > this.last) {
        this.last = number;
        this.markDue = true;
      }
    }
    if (tags?.ending === 'completed' || tags?.ending === 'paused') this.ending = tags.ending;
  }

  /** Her voice began, `atMs` into the recording: a question just given is
   * put from here. */
  speaking(atMs: number): void {
    if (!this.markDue) return;
    this.markDue = false;
    this.marks.push(Math.max(0, Math.round(atMs)));
  }

  /** A reply of hers ended. On a simple call she hangs up herself, with
   * `end_call` (2026-10-03): the call ends the way she says, once her
   * goodbye has been heard. */
  replied(output: ReplyOutput[] | undefined): void {
    const hangUp = (output ?? []).find(
      (item) => item.type === 'function_call' && item.name === 'end_call',
    );
    if (!hangUp || this.ending) return;
    let reason: unknown;
    try {
      reason = (JSON.parse(hangUp.arguments ?? '{}') as { reason?: unknown }).reason;
    } catch {
      reason = undefined;
    }
    this.ending = reason === 'not_a_good_time' ? 'paused' : 'completed';
  }

  /** How many questions were put to the candidate. */
  get asked(): number {
    return this.marks.length;
  }
}

/** "4:05", minutes and seconds, as a countdown reads. */
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
}
