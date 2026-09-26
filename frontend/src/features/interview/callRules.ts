/**
 * The conversation, as rules rather than plumbing (D21) — kept apart from
 * WebRTC so it can be tested.
 *
 * **The page drives every turn; the model never answers on its own.** When the
 * model was left to reply by itself and fetch questions through a tool, it
 * spoke twice per turn ("let me think about the next question…", then the
 * question) and the round trips left long silences. Now, each time the
 * candidate finishes, `InterviewFlow` makes **one** request: a short
 * acknowledgement and the exact next line — with the model free, inside that
 * one reply, to repeat a question, steer back from something off topic, or
 * ask one follow-up. What it actually said is read back from its transcript,
 * and only a line that was really said moves the interview on.
 */

/** Recording formats in the order they are tried. Chrome and Firefox record
 * Opus in WebM; Safari records AAC in MP4. All three are small at voice bitrates. */
const RECORDING_TYPES = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'];

/** A voice bitrate: five minutes is well under a megabyte. */
export const RECORDING_BITS_PER_SECOND = 24_000;

export function recordingType(isSupported: (type: string) => boolean): string | undefined {
  return RECORDING_TYPES.find((type) => isSupported(type));
}

/** The session's lines and questions, as the server froze them. */
export interface CallScript {
  greeting: string;
  opening: string;
  questions: string[];
  closing: string;
  /** What to do once a question is answered, by its position — the budget. */
  notes: Record<string, string>;
}

/** One reply the page asks the model for. */
export interface Turn {
  instructions: string;
  /** Only the reply after "is this a good time?" may end the call. */
  mayEnd: boolean;
}

// Every reply's own instructions replace the session's, so each carries the
// few words of character it needs — short, because it is read every turn.
const VOICE =
  'You are Maya, a warm, polite AI interviewer on a short voice call. Speak English, naturally and briefly.';

const said = (line: string) => `say exactly: "${line}"`;

type Step =
  | { kind: 'greeting' }
  | { kind: 'opening' }
  | { kind: 'question'; index: number }
  | { kind: 'budget' }
  | { kind: 'closing' }
  | { kind: 'goodbye' };

export class InterviewFlow {
  /** Where the conversation is: the last line the candidate has heard. */
  private step: Step = { kind: 'greeting' };
  /** The line the reply in flight was asked to reach, and when it started. */
  private target: { step: Step; line: string; startedAt: number | null } | null = null;
  /** The last thing asked of the candidate, for a check-in after a silence. */
  private lastAsked = '';
  readonly marks: number[] = [];

  constructor(private readonly script: CallScript) {}

  /** The first reply: the greeting, word for word. */
  start(): Turn {
    this.aim({ kind: 'greeting' }, this.script.greeting);
    return { instructions: `${VOICE} ${said(this.script.greeting)} Nothing else.`, mayEnd: false };
  }

  /** The candidate has finished speaking. What to say next, or null when
   * there is nothing more to say. */
  candidateSpoke(): Turn | null {
    const { questions, notes, closing, opening } = this.script;
    const step = this.step;
    switch (step.kind) {
      case 'greeting':
        this.aim({ kind: 'opening' }, opening);
        return {
          instructions: `${VOICE} Reply warmly in three to six words to what they said, then ${said(opening)}`,
          mayEnd: false,
        };
      case 'opening':
        return this.first(questions[0]);
      case 'question': {
        const note = notes[String(step.index)];
        const next = questions[step.index + 1];
        if (note) {
          this.aim({ kind: 'closing' }, closing);
          return {
            instructions: `${VOICE} ${note} If you do not ask about the budget, say "Thank you." and then ${said(closing)}`,
            mayEnd: false,
          };
        }
        return next === undefined
          ? this.toClosing(questions[step.index])
          : this.toQuestion(step.index + 1, questions[step.index]);
      }
      case 'budget':
        this.aim({ kind: 'closing' }, closing);
        return {
          instructions: `${VOICE} Accept their answer warmly in a few words, such as "Thank you, I'll note that for the team.", and never argue. Then ${said(closing)}`,
          mayEnd: false,
        };
      case 'closing':
        this.aim({ kind: 'goodbye' }, '');
        return {
          instructions: `${VOICE} If they asked anything, say the hiring team will get back to them on it. Then thank them by name and wish them a good day, in one or two short sentences. Ask nothing else.`,
          mayEnd: false,
        };
      default:
        return null;
    }
  }

  /** The model started speaking the reply in flight — the moment its line
   * begins, in milliseconds into the recording. */
  replyStarted(atMs: number): void {
    if (this.target && this.target.startedAt === null) this.target.startedAt = atMs;
  }

  /** What the model actually said. Only a line it really said moves the
   * conversation on; a repeat or a follow-up leaves it where it was.
   *
   * Returns a reply to ask for straight away when this one **stalled** — said
   * neither its line nor anything the candidate could answer ("Okay,
   * thanks." and nothing more, measured live): the candidate would otherwise
   * sit waiting for a question that never came. */
  replySaid(transcript: string): Turn | null {
    const target = this.target;
    if (!target) return null;
    this.target = null;
    const closed = target.step.kind === 'closing' && sounds(transcript, target.line);
    if (target.step.kind === 'closing' && !closed && /budget/i.test(transcript)) {
      // The budget was raised: their answer to it comes before the closing.
      this.step = { kind: 'budget' };
      this.lastAsked = transcript;
      return null;
    }
    if (target.line !== '' && !sounds(transcript, target.line)) {
      if (transcript.includes('?')) return null;
      this.aim(target.step, target.line);
      return { instructions: `${VOICE} Now ${said(target.line)} Nothing else.`, mayEnd: false };
    }
    this.step = target.step;
    if (target.line) this.lastAsked = target.line;
    if (target.step.kind === 'question') {
      this.marks[target.step.index] = Math.max(0, Math.round(target.startedAt ?? 0));
    }
    return null;
  }

  /** The candidate spoke over a reply before it finished. Its line was not
   * heard, so the next turn asks for it again. */
  replyInterrupted(): void {
    this.target = null;
  }

  /** A check-in after a silence: can they hear, and the last line again. */
  checkIn(): Turn {
    const again = this.lastAsked ? `, then ask again, briefly: "${this.lastAsked}"` : '';
    return {
      instructions: `${VOICE} The candidate has been quiet. In one short sentence, check they can hear you${again}.`,
      mayEnd: false,
    };
  }

  /** The five minutes are up: a goodbye, nothing else. */
  timeUp(): Turn {
    this.aim({ kind: 'goodbye' }, '');
    return {
      instructions: `${VOICE} The time is up. In one short sentence, thank them for their time and say the hiring team will be in touch. Do not comment on their answers.`,
      mayEnd: false,
    };
  }

  /** Whether the goodbye has been said: the call can close. */
  get finished(): boolean {
    return this.step.kind === 'goodbye';
  }

  /** How many questions the candidate has actually been asked. */
  get asked(): number {
    return this.marks.filter((mark) => mark !== undefined).length;
  }

  /** The question being answered, by number from 1. */
  get current(): { number: number; of: number; text: string } | null {
    const step = this.step;
    if (step.kind !== 'question') return null;
    return {
      number: step.index + 1,
      of: this.script.questions.length,
      text: this.script.questions[step.index],
    };
  }

  private aim(step: Step, line: string): void {
    this.target = { step, line, startedAt: null };
  }

  private first(question: string): Turn {
    this.aim({ kind: 'question', index: 0 }, question);
    return {
      instructions: `${VOICE} If they said now is not a good time, tell them warmly they can open the same link again later, then call end_interview with reason "not_a_good_time". Otherwise say "Great." and then ${said(question)}`,
      mayEnd: true,
    };
  }

  private toQuestion(index: number, previous: string): Turn {
    const question = this.script.questions[index];
    this.aim({ kind: 'question', index }, question);
    return {
      instructions: `${VOICE} You had asked: "${previous}". If they asked you to repeat it, or did not really answer, repeat it briefly instead and stop. If their answer was unclear, ask one short follow-up instead and stop. If they asked about the role, pay or next steps, say the hiring team will get back to them. Otherwise say a two or three word neutral acknowledgement, never praise, and then ${said(question)}`,
      mayEnd: false,
    };
  }

  private toClosing(previous: string): Turn {
    this.aim({ kind: 'closing' }, this.script.closing);
    return {
      instructions: `${VOICE} You had asked: "${previous}". If they asked you to repeat it, repeat it briefly instead and stop. Otherwise say "Thank you." and then ${said(this.script.closing)}`,
      mayEnd: false,
    };
  }
}

/** Whether a transcript says a line: most of its longer words, in any order —
 * loose enough for "Could you tell me" against "Can you tell me". */
export function sounds(transcript: string, line: string): boolean {
  const words = (text: string) =>
    text
      .toLowerCase()
      .replace(/[^a-z0-9 ]/g, ' ')
      .split(/\s+/)
      .filter((word) => word.length > 3);
  const heard = new Set(words(transcript));
  const wanted = words(line);
  if (wanted.length === 0) return true;
  return wanted.filter((word) => heard.has(word)).length / wanted.length >= 0.6;
}

/** "4:05" — minutes and seconds, as a countdown reads. */
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
}

/** A silence this long after Maya stops, and she checks in. */
export const SILENCE_MS = 12_000;
/** In a row, before she lets the silence be. */
export const MAX_NUDGES = 2;
