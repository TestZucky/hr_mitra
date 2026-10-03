import { useCallback, useEffect, useRef, useState } from 'react';
import type { StartedInterview } from '@/types';
import { ApiError } from '@/lib/api';
import {
  CallWatch,
  RECORDING_BITS_PER_SECOND,
  recordingType,
  type CallEvent,
  type Ending,
} from './callRules';

/**
 * The call itself (D21), between this browser and OpenAI's GPT-Live model,
 * nothing of ours is in the audio path.
 *
 * - **WebRTC** carries the voices both ways; a data channel carries the
 *   call's events. Full duplex (2026-10-03): she listens while she speaks,
 *   and handles pauses and interruptions herself.
 * - **Maya runs the call** from her brief. Our server, on its own line into
 *   the call, starts her greeting, keeps time, and ends the session. The page
 *   sends the call nothing: it reads both sides' words (`CallWatch`) to show
 *   who is speaking and what she is saying, and the end of the session.
 * - **Two recordings**: the whole call, for the HR to listen to, and the
 *   candidate's voice alone, which the server transcribes and scores.
 *
 * A call ends one of three ways: **completed**, the server ended the session
 * after her goodbye or at the time limit, and the recording is sent;
 * **paused**, leaving, a dropped line, or the server saying the candidate
 * asked to talk later, and the link still works; or **failed** to send.
 */

export type CallPhase =
  'connecting' | 'live' | 'closing' | 'sending' | 'done' | 'paused' | 'failed';

export interface CallState {
  phase: CallPhase;
  secondsLeft: number;
  /** What Maya is saying now, as a caption. */
  caption: string | null;
  speaking: 'agent' | 'candidate' | null;
  muted: boolean;
  /** The microphone stays off until Maya's greeting has been heard
   * (2026-10-02): a "hello" or room noise over it was taken as the
   * candidate's turn, and she answered that ("I can't hear you") instead of
   * greeting them. */
  awaitingGreeting: boolean;
  error: string | null;
}

export interface CallApi {
  state: CallState;
  /** Mute or unmute the candidate's microphone. */
  toggleMute: () => void;
  /** Leave now without using the link up. */
  leave: () => void;
  /** Send the finished recording again, after a failed send. */
  resend: () => void;
}

type Recording = { call: Blob; microphone: Blob; questionMarks: number[] };
type Send = (recording: Recording) => Promise<void>;
/** Hands the page's WebRTC offer to our server, which opens the call with its
 * own key and returns OpenAI's answer. The page never holds a key. */
type OpenCall = (offerSdp: string) => Promise<string>;
// What the candidate reads when the recording could not be sent: it is kept
// in the browser (`delivery.ts`), so closing the page loses nothing.
export const KEPT_NOTE =
  'Your interview could not be sent yet. Check your connection and try again. ' +
  'If you close this page, it will be sent the next time you open this link on this device.';
// Nobody has said anything for this long: nobody is speaking.
const QUIET_MS = 1_200;
// The server hangs up at the time limit; if it never does (its line into the
// call was lost), the page ends the call this long after, so no call runs on.
// The server's own hard stop (`OVERRUN_SECONDS` in `listener.py`).
const OVERRUN_MS = 60_000;
// If the greeting's end never arrives, the microphone opens anyway after this.
const GREETING_FALLBACK_MS = 10_000;
// How long a dropped connection may take to come back before the call is paused.
const RECONNECT_GRACE_MS = 5_000;

export function useInterviewCall(
  started: StartedInterview,
  send: Send,
  openCall: OpenCall,
): CallApi {
  const [state, setState] = useState<CallState>({
    phase: 'connecting',
    secondsLeft: started.maxSeconds,
    caption: null,
    speaking: null,
    muted: false,
    awaitingGreeting: true,
    error: null,
  });
  const update = useCallback(
    (change: Partial<CallState>) => setState((previous) => ({ ...previous, ...change })),
    [],
  );

  // Everything the call holds, released in one place.
  const call = useRef<{
    pc: RTCPeerConnection;
    channel: RTCDataChannel;
    microphone: MediaStream;
    context: AudioContext;
    recorders: MediaRecorder[];
    chunks: Blob[][];
    watch: CallWatch;
    quiet: number | undefined;
    overrun: number | undefined;
    greeting: number | undefined;
    ending: boolean;
    finished: Recording | null;
  } | null>(null);
  // Read when the server hangs up: past the time, the call was completed.
  const timeUp = useRef(false);

  const release = useCallback(() => {
    const held = call.current;
    if (!held) return;
    window.clearTimeout(held.quiet);
    window.clearTimeout(held.greeting);
    window.clearTimeout(held.overrun);
    held.channel.close();
    held.pc.close();
    held.microphone.getTracks().forEach((track) => track.stop());
    void held.context.close();
  }, []);

  const upload = useCallback(
    async (recording: Recording) => {
      update({ phase: 'sending', error: null });
      try {
        await send(recording);
        update({ phase: 'done' });
      } catch (cause) {
        // The server heard her goodbye before any question: they asked to
        // talk later, and the link stays theirs (2026-10-03).
        if (cause instanceof ApiError && cause.code === 'CALL_PAUSED') {
          update({ phase: 'paused', error: null });
          return;
        }
        update({ phase: 'failed', error: KEPT_NOTE });
      }
    },
    [send, update],
  );

  const stopRecording = useCallback(async (): Promise<[Blob, Blob] | null> => {
    const held = call.current;
    if (!held) return null;
    const stopped = held.recorders.map(
      (recorder, index) =>
        new Promise<Blob>((resolve) => {
          const done = () =>
            resolve(new Blob(held.chunks[index], { type: recorder.mimeType.split(';')[0] }));
          if (recorder.state === 'inactive') return done();
          recorder.onstop = done;
          recorder.stop();
        }),
    );
    const [whole, candidate] = await Promise.all(stopped);
    return [whole, candidate];
  }, []);

  const end = useCallback(
    async (outcome: Ending) => {
      const held = call.current;
      if (!held || held.ending) return;
      held.ending = true;
      update({ phase: 'closing', speaking: null });
      const recorded = await stopRecording();
      release();
      if (outcome === 'paused' || !recorded) {
        update({ phase: 'paused' });
        return;
      }
      held.finished = {
        call: recorded[0],
        microphone: recorded[1],
        // Which question each answer is under is the server's to know, from
        // what it heard on the call.
        questionMarks: [],
      };
      await upload(held.finished);
    },
    [release, stopRecording, update, upload],
  );

  /** The line closed under the page: the server hung up, or it dropped. */
  const closed = useCallback(() => {
    const held = call.current;
    if (!held) return;
    void end(held.watch.ending ?? (timeUp.current ? 'completed' : 'paused'));
  }, [end]);

  useEffect(() => {
    let cancelled = false;
    const connect = async () => {
      const type = recordingType((candidate) => MediaRecorder.isTypeSupported(candidate));
      const microphone = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (cancelled) {
        microphone.getTracks().forEach((track) => track.stop());
        return;
      }
      // Off until the greeting has been heard: nothing the candidate's room
      // makes reaches her before she has said hello.
      microphone.getAudioTracks().forEach((track) => (track.enabled = false));
      const openMicrophone = () => {
        const held = call.current;
        if (!held || held.greeting === undefined) return;
        window.clearTimeout(held.greeting);
        held.greeting = undefined;
        microphone.getAudioTracks().forEach((track) => (track.enabled = true));
        update({ awaitingGreeting: false });
      };

      const context = new AudioContext();
      const mixed = context.createMediaStreamDestination();
      context.createMediaStreamSource(microphone).connect(mixed);

      const pc = new RTCPeerConnection();
      const speaker = new Audio();
      speaker.autoplay = true;
      pc.ontrack = (event) => {
        const [remote] = event.streams;
        speaker.srcObject = remote;
        // Maya's voice joins the recording of the whole call.
        context.createMediaStreamSource(remote).connect(mixed);
      };
      microphone.getTracks().forEach((track) => pc.addTrack(track, microphone));
      // A mobile network drops for a moment and comes back: `disconnected` is
      // that moment, often recovered by itself within seconds, so it gets a
      // grace period before the call is given up. `failed` and `closed` are
      // final, and are also how a hang-up by the server arrives.
      let dropped: ReturnType<typeof setTimeout> | undefined;
      pc.onconnectionstatechange = () => {
        clearTimeout(dropped);
        if (pc.connectionState === 'failed' || pc.connectionState === 'closed') {
          closed();
        } else if (pc.connectionState === 'disconnected') {
          dropped = setTimeout(closed, RECONNECT_GRACE_MS);
        }
      };

      const options = { mimeType: type, audioBitsPerSecond: RECORDING_BITS_PER_SECOND };
      const recorders = [
        new MediaRecorder(mixed.stream, options),
        new MediaRecorder(microphone, options),
      ];
      const chunks: Blob[][] = [[], []];
      recorders.forEach((recorder, index) => {
        recorder.ondataavailable = (event) => {
          if (event.data.size) chunks[index].push(event.data);
        };
      });

      const channel = pc.createDataChannel('oai-events');
      call.current = {
        pc,
        channel,
        microphone,
        context,
        recorders,
        chunks,
        watch: new CallWatch(),
        quiet: undefined,
        greeting: undefined,
        overrun: undefined,
        ending: false,
        finished: null,
      };

      channel.onopen = () => {
        const held = call.current;
        if (!held) return;
        try {
          // Both recordings start together, so a time in one is a time in both.
          recorders.forEach((recorder) => recorder.start(1000));
        } catch {
          // Without a recording there is no interview to keep: say so, and
          // leave the link working, rather than sit at "Connecting…".
          held.ending = true;
          release();
          update({
            phase: 'paused',
            error: 'Your browser could not record the call. Try another browser, or start again.',
          });
          return;
        }
        update({ phase: 'live' });
        // Our server starts her greeting now that the audio reaches them.
        held.greeting = window.setTimeout(openMicrophone, GREETING_FALLBACK_MS);
        held.overrun = window.setTimeout(
          () => {
            timeUp.current = true;
            void end('completed');
          },
          started.maxSeconds * 1000 + OVERRUN_MS,
        );
      };
      channel.onclose = closed;

      channel.onmessage = (message) => {
        const held = call.current;
        if (!held) return;
        const event = JSON.parse(String(message.data)) as CallEvent;
        const speaking = held.watch.heard(event, performance.now());
        if (speaking) {
          update({ speaking, caption: held.watch.caption.trim() || null });
          window.clearTimeout(held.quiet);
          held.quiet = window.setTimeout(() => {
            update({ speaking: null });
            // Her first line, the greeting, is over: their turn.
            if (speaking === 'agent') openMicrophone();
          }, QUIET_MS);
        } else if (held.watch.ending) {
          // The server ended the session: after her goodbye, or at the time.
          void end(held.watch.ending);
        }
      };

      const offer = await pc.createOffer();
      await pc.setLocalDescription(offer);
      const answer = await openCall(offer.sdp ?? '');
      await pc.setRemoteDescription({ type: 'answer', sdp: answer });
    };

    connect().catch(() => {
      if (cancelled) return;
      release();
      update({
        phase: 'paused',
        error:
          'The call could not be connected. Check your microphone and connection, then start again.',
      });
    });
    return () => {
      cancelled = true;
      // Leaving the page is not the call ending: nothing more to do.
      if (call.current) call.current.ending = true;
      release();
    };
    // One call per session: the effect runs once for the session it was given.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [started]);

  // The countdown, from the moment the call is live. The server keeps the real
  // time and says goodbye at zero; this is what the candidate sees.
  useEffect(() => {
    if (state.phase !== 'live') return;
    const timer = window.setInterval(() => {
      setState((previous) => {
        const secondsLeft = previous.secondsLeft - 1;
        if (secondsLeft <= 0) timeUp.current = true;
        return { ...previous, secondsLeft };
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [state.phase]);

  const toggleMute = useCallback(() => {
    const held = call.current;
    // Before the greeting the microphone is not theirs to turn on yet.
    if (!held || state.awaitingGreeting) return;
    const muted = !state.muted;
    held.microphone.getAudioTracks().forEach((track) => (track.enabled = !muted));
    update({ muted });
  }, [state.muted, state.awaitingGreeting, update]);

  const leave = useCallback(() => void end('paused'), [end]);
  const resend = useCallback(() => {
    const finished = call.current?.finished;
    if (finished) void upload(finished);
  }, [upload]);

  return { state, toggleMute, leave, resend };
}
