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
  /** The one gentle counter on salary, when there is a budget to hold to. */
  negotiation?: string | null;
}

/** One reply the page asks the model for. */
export interface Turn {
  instructions: string;
  /** Only the reply after "is this a good time?" may end the call. */
  mayEnd: boolean;
}

// Every reply's own instructions replace the session's, so each carries the
// few words of character it needs.
const VOICE =
  'You are Maya, a warm, friendly AI interviewer on a short voice call. Talk like a real person: natural, relaxed and brief. English only.';

// Measured live: asked "what is 2+2?" mid-interview, the model answered "4"
// and moved on. Anything outside the interview is declined, and the same
// question asked again — so the interview only moves when it is answered.
const OFF_TOPIC =
  'If they asked you anything unrelated to this interview or the role (general knowledge, maths, news, famous people, anything else), do not answer it: say kindly that you can only talk about this interview and the role, and ask your last question again.';

const ROLE_QUESTION =
  'If they asked about the role, the pay or the next steps, say the hiring team will get back to them on that.';

// Not "Okay, thanks." every time: a reaction that shows she listened.
// And no verdicts in passing: "a great fit" or "a big jump" tells a candidate
// something the hiring team has not decided (measured live, both said).
const REACT =
  'React naturally in one short sentence that shows you listened (you may mention something they said). Do not judge or praise: never say they are a good fit, strong or experienced, and never call a salary high, low or a big jump.';

type Step =
  | { kind: 'greeting' }
  | { kind: 'opening' }
  | { kind: 'question'; index: number }
  | { kind: 'budget' }
  | { kind: 'haggle' }
  | { kind: 'closing' }
  | { kind: 'goodbye' };

interface Target {
  /** Where the conversation is once this reply lands. */
  step: Step;
  /** What the reply was meant to say, for a reply that stalls. */
  line: string;
  /** Whether a transcript said it. */
  landed: (transcript: string) => boolean;
  /** Where the conversation is instead, when the reply asked something else
   * that the candidate is now answering (the budget, then the counter). */
  asked?: Step;
  startedAt: number | null;
}

const saying = (line: string) => (transcript: string) => sounds(transcript, line);

export class InterviewFlow {
  /** Where the conversation is: the last line the candidate has heard. */
  private step: Step = { kind: 'greeting' };
  private target: Target | null = null;
  /** Where the conversation was before the last line landed — for taking it
   * back if the candidate cut Maya off before hearing it. */
  private before: { step: Step; lastAsked: string } | null = null;
  /** The last thing asked of the candidate, for a check-in after a silence. */
  private lastAsked = '';
  readonly marks: number[] = [];

  constructor(private readonly script: CallScript) {}

  /** The first reply: the greeting, word for word. */
  start(): Turn {
    this.aim({ kind: 'greeting' }, this.script.greeting, saying(this.script.greeting));
    return {
      instructions: `${VOICE} Say exactly: "${this.script.greeting}" Nothing else.`,
      mayEnd: false,
    };
  }

  /** The candidate has finished speaking. What to say next, or null when
   * there is nothing more to say. */
  candidateSpoke(): Turn | null {
    const { questions, notes, closing, opening, negotiation } = this.script;
    const step = this.step;
    switch (step.kind) {
      case 'greeting':
        // The disclosure in her own words, after answering them like a person
        // would — it must be said, so it is checked for, not scripted.
        this.aim({ kind: 'opening' }, opening, (transcript) => /record/i.test(transcript));
        return {
          instructions: `${VOICE} Respond naturally to what they said; if they asked how you are, answer briefly. Then, in your own words, cover this: "${opening}"`,
          mayEnd: false,
        };
      case 'opening':
        return this.firstQuestion(questions[0]);
      case 'question': {
        const note = notes[String(step.index)];
        if (note) {
          this.aim({ kind: 'closing' }, closing, saying(closing), { kind: 'budget' });
          return {
            instructions: `${VOICE} ${note} If their expectation is within the budget, ${REACT} Then say: "${closing}" ${OFF_TOPIC}`,
            mayEnd: false,
          };
        }
        const next = questions[step.index + 1];
        return next === undefined
          ? this.toClosing(questions[step.index])
          : this.toQuestion(step.index + 1, questions[step.index]);
      }
      case 'budget':
        if (negotiation) {
          this.aim({ kind: 'closing' }, closing, saying(closing), { kind: 'haggle' });
          return {
            instructions: `${VOICE} ${negotiation} If you thanked them because they agreed, then say: "${closing}"`,
            mayEnd: false,
          };
        }
        return this.settle();
      case 'haggle':
        return this.settle();
      case 'closing':
        this.aim({ kind: 'goodbye' }, '', () => true);
        return {
          instructions: `${VOICE} If they asked about the role, the pay or the next steps, say the hiring team will get back to them on it; if they asked anything unrelated, say kindly you can only help with this interview. Then thank them by name and wish them a good day, in one or two short sentences. Ask nothing else.`,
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
   * conversation on; a repeat, a follow-up or a declined off-topic question
   * leaves it where it was.
   *
   * Returns a reply to ask for straight away when this one **stalled** — said
   * neither its line nor anything the candidate could answer ("Okay,
   * thanks." and nothing more, measured live): the candidate would otherwise
   * sit waiting for a question that never came. */
  replySaid(transcript: string): Turn | null {
    const target = this.target;
    if (!target) return null;
    this.target = null;
    if (target.landed(transcript)) {
      this.before = { step: this.step, lastAsked: this.lastAsked };
      this.step = target.step;
      if (target.line) this.lastAsked = target.line;
      if (target.step.kind === 'question') {
        this.marks[target.step.index] = Math.max(0, Math.round(target.startedAt ?? 0));
      }
      return null;
    }
    if (transcript.includes('?')) {
      // A question of its own: the budget, the counter, a follow-up, or the
      // last question again after an off-topic one. The candidate answers it.
      if (target.asked) this.step = target.asked;
      this.lastAsked = transcript;
      return null;
    }
    this.aim(target.step, target.line, target.landed, target.asked);
    return { instructions: `${VOICE} Now say: "${target.line}" Nothing else.`, mayEnd: false };
  }

  /** The candidate spoke over a reply before it finished. Its line was not
   * heard, so the next turn asks for it again. */
  replyInterrupted(): void {
    this.target = null;
  }

  /** The candidate cut Maya off while her last reply was still playing — it
   * was made in full, but not heard in full. That line is taken back, so the
   * next reply says it again (measured live: asked "can you say that again?",
   * she went straight on to the next question). */
  replyCutOff(): void {
    if (!this.before) return;
    const step = this.step;
    if (step.kind === 'question') delete this.marks[step.index];
    this.step = this.before.step;
    this.lastAsked = this.before.lastAsked;
    this.before = null;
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
    this.aim({ kind: 'goodbye' }, '', () => true);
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

  private aim(
    step: Step,
    line: string,
    landed: (transcript: string) => boolean,
    asked?: Step,
  ): void {
    this.before = null;
    this.target = { step, line, landed, asked, startedAt: null };
  }

  private firstQuestion(question: string): Turn {
    this.aim({ kind: 'question', index: 0 }, question, saying(question));
    return {
      instructions: `${VOICE} If they said now is not a good time, tell them warmly they can open the same link again later, then call end_interview with reason "not_a_good_time". If they asked you anything unrelated to this interview, say kindly you can only talk about the interview, and ask again if now is a good time. Otherwise say something brief and natural, and ask: "${question}"`,
      mayEnd: true,
    };
  }

  private toQuestion(index: number, previous: string): Turn {
    const question = this.script.questions[index];
    this.aim({ kind: 'question', index }, question, saying(question));
    return {
      instructions: `${VOICE} Your last question was: "${previous}". Now look at their reply. ${OFF_TOPIC} If they asked you to repeat it, repeat it more simply. If their answer was unclear, ask one short follow-up about it. In those cases stop there. ${ROLE_QUESTION} Otherwise: ${REACT} Then ask: "${question}"`,
      mayEnd: false,
    };
  }

  private toClosing(previous: string): Turn {
    const { closing } = this.script;
    this.aim({ kind: 'closing' }, closing, saying(closing));
    return {
      instructions: `${VOICE} Your last question was: "${previous}". ${OFF_TOPIC} If they asked you to repeat it, repeat it more simply and stop. Otherwise: ${REACT} Then say: "${closing}"`,
      mayEnd: false,
    };
  }

  /** Their last word on salary, accepted: noted for the team, then the close. */
  private settle(): Turn {
    const { closing } = this.script;
    this.aim({ kind: 'closing' }, closing, saying(closing));
    return {
      instructions: `${VOICE} Accept whatever they said about salary, warmly and respectfully, and say you will share it with the hiring team. Never argue or ask again. Then say: "${closing}"`,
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
