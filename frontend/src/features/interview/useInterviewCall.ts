import { useCallback, useEffect, useRef, useState } from 'react';
import type { StartedInterview } from '@/types';
import {
  InterviewFlow,
  MAX_NUDGES,
  RECORDING_BITS_PER_SECOND,
  RUNNING_OUT_AT_SECONDS,
  SILENCE_MS,
  recordingType,
  type Turn,
} from './callRules';

/**
 * The call itself (D21), between this browser and OpenAI's realtime model,
 * nothing of ours is in the audio path.
 *
 * - **WebRTC** carries the voices both ways; a data channel carries the
 *   model's events. The model hears the candidate and is interrupted the
 *   moment they speak.
 * - **The page decides every reply** (`InterviewFlow`): the model does not
 *   answer on its own. When the candidate finishes a turn, one request goes
 *   out with the exact next line, and what the model said is read back to
 *   move the interview on, so there are no double replies and no waiting on
 *   a tool round trip.
 * - **Two recordings**: the whole call, for the HR to listen to, and the
 *   candidate's voice alone, which the server transcribes and scores.
 * - **Ten minutes at most**, counted here; at zero Maya says goodbye.
 *
 * A call ends one of three ways: **completed**, the goodbye after the last
 * question, or time up, and the recording is sent; **paused**, not a good
 * time, leaving, or a dropped line, and nothing is sent, the link still
 * works; or **failed** to send.
 */

export type CallPhase =
  'connecting' | 'live' | 'closing' | 'sending' | 'done' | 'paused' | 'failed';

export interface CallState {
  phase: CallPhase;
  secondsLeft: number;
  /** The question being answered, by number from 1, and its words. */
  question: { number: number; of: number; text: string } | null;
  speaking: 'agent' | 'candidate' | null;
  muted: boolean;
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
// If the goodbye's end never arrives, the line closes anyway after this.
const GOODBYE_FALLBACK_MS = 10_000;
// How long a dropped connection may take to come back before the call is paused.
const RECONNECT_GRACE_MS = 5_000;

interface RealtimeEvent {
  type: string;
  response?: {
    status?: string;
    output?: {
      type?: string;
      name?: string;
      arguments?: string;
      content?: { transcript?: string }[];
    }[];
  };
}

export function useInterviewCall(
  started: StartedInterview,
  send: Send,
  openCall: OpenCall,
): CallApi {
  const [state, setState] = useState<CallState>({
    phase: 'connecting',
    secondsLeft: started.maxSeconds,
    question: null,
    speaking: null,
    muted: false,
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
    startedAt: number;
    flow: InterviewFlow;
    // A reply is being made; a turn that ends meanwhile waits for it.
    replying: boolean;
    waitingTurn: boolean;
    quiet: number | undefined;
    nudges: number;
    // Set once the call is to end: it closes when the last words are heard.
    leaving: 'completed' | 'paused' | null;
    ending: boolean;
    finished: Recording | null;
  } | null>(null);

  const release = useCallback(() => {
    const held = call.current;
    if (!held) return;
    window.clearTimeout(held.quiet);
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
      } catch {
        update({
          phase: 'failed',
          error: KEPT_NOTE,
        });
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
    async (outcome: 'completed' | 'paused') => {
      const held = call.current;
      if (!held || held.ending) return;
      held.ending = true;
      update({ phase: 'closing', speaking: null });
      const recorded = await stopRecording();
      release();
      // A call that never reached a question has nothing to score.
      if (outcome === 'paused' || !recorded || held.flow.asked === 0) {
        update({ phase: 'paused' });
        return;
      }
      held.finished = {
        call: recorded[0],
        microphone: recorded[1],
        questionMarks: held.flow.marks,
      };
      await upload(held.finished);
    },
    [release, stopRecording, update, upload],
  );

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
      // grace period before the call is given up. `failed` is final.
      let dropped: ReturnType<typeof setTimeout> | undefined;
      pc.onconnectionstatechange = () => {
        clearTimeout(dropped);
        if (pc.connectionState === 'failed') {
          void end('paused');
        } else if (pc.connectionState === 'disconnected') {
          dropped = setTimeout(() => void end('paused'), RECONNECT_GRACE_MS);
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
      const flow = new InterviewFlow({
        greeting: started.greeting,
        opening: started.opening,
        questions: started.questions,
        closing: started.closing,
        notes: started.notes,
        negotiation: started.negotiation,
        roleFacts: started.roleFacts,
        technical: started.technical,
      });
      call.current = {
        pc,
        channel,
        microphone,
        context,
        recorders,
        chunks,
        startedAt: 0,
        flow,
        replying: false,
        waitingTurn: false,
        quiet: undefined,
        nudges: 0,
        leaving: null,
        ending: false,
        finished: null,
      };

      const sendEvent = (event: object) => channel.send(JSON.stringify(event));
      const ask = (turn: Turn) => {
        const held = call.current;
        if (!held) return;
        held.replying = true;
        sendEvent({
          type: 'response.create',
          response: {
            instructions: turn.instructions,
            tool_choice: turn.mayEnd ? 'auto' : 'none',
            ...(turn.question === undefined
              ? {}
              : { metadata: { step: 'question', index: String(turn.question) } }),
          },
        });
      };
      const nextTurn = () => {
        const held = call.current;
        if (!held || held.leaving) return;
        const turn = held.flow.candidateSpoke();
        if (turn) ask(turn);
        update({ question: held.flow.current });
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
        held.startedAt = performance.now();
        update({ phase: 'live' });
        ask(flow.start());
      };

      channel.onmessage = (message) => {
        const held = call.current;
        if (!held) return;
        const event = JSON.parse(String(message.data)) as RealtimeEvent;
        switch (event.type) {
          case 'output_audio_buffer.started':
            window.clearTimeout(held.quiet);
            held.flow.replyStarted(performance.now() - held.startedAt);
            update({ speaking: 'agent' });
            break;
          case 'output_audio_buffer.stopped':
            update({ speaking: null });
            if (held.leaving) {
              void end(held.leaving);
              break;
            }
            // A candidate who says nothing is checked in on, gently, twice at
            // most in a row.
            window.clearTimeout(held.quiet);
            if (held.nudges < MAX_NUDGES) {
              held.quiet = window.setTimeout(() => {
                held.nudges += 1;
                ask(held.flow.checkIn());
              }, SILENCE_MS);
            }
            break;
          case 'output_audio_buffer.cleared':
            // The candidate spoke over Maya and her voice was cut: what she was
            // saying was not heard in full.
            held.flow.replyCutOff();
            update({ speaking: null, question: held.flow.current });
            break;
          case 'input_audio_buffer.speech_started':
            window.clearTimeout(held.quiet);
            held.nudges = 0;
            update({ speaking: 'candidate' });
            break;
          case 'input_audio_buffer.speech_stopped':
            update({ speaking: null });
            break;
          case 'input_audio_buffer.committed':
            // The candidate has finished a turn: Maya replies, once.
            if (held.replying) held.waitingTurn = true;
            else nextTurn();
            break;
          case 'response.done': {
            held.replying = false;
            const output = event.response?.output ?? [];
            if (event.response?.status === 'completed') {
              const transcript = output
                .flatMap((item) => item.content ?? [])
                .map((part) => part.transcript ?? '')
                .join(' ');
              const stalled = held.flow.replySaid(transcript);
              if (stalled) {
                // Said nothing to answer: straight on with the line it was
                // meant to say, rather than leave the candidate waiting.
                ask(stalled);
                update({ question: held.flow.current });
                break;
              }
            } else {
              // Talked over: the line was not heard, so it is asked for again.
              held.flow.replyInterrupted();
            }
            update({ question: held.flow.current });
            const ended = output.find(
              (item) => item.type === 'function_call' && item.name === 'end_interview',
            );
            if (ended) {
              held.leaving = 'paused';
            } else if (held.flow.finished && !held.leaving) {
              held.leaving = 'completed';
            }
            if (held.leaving) {
              window.clearTimeout(held.quiet);
              const leaving = held.leaving;
              window.setTimeout(() => void end(leaving), GOODBYE_FALLBACK_MS);
            } else if (held.waitingTurn) {
              held.waitingTurn = false;
              nextTurn();
            }
            break;
          }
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
      release();
    };
    // One call per session: the effect runs once for the session it was given.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [started]);

  // The countdown, from the moment the call is live.
  useEffect(() => {
    if (state.phase !== 'live') return;
    const timer = window.setInterval(() => {
      setState((previous) => ({ ...previous, secondsLeft: previous.secondsLeft - 1 }));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [state.phase]);

  // Two minutes left: Maya says so in her next reply, once.
  useEffect(() => {
    if (state.phase !== 'live' || state.secondsLeft !== RUNNING_OUT_AT_SECONDS) return;
    call.current?.flow.timeRunningOut();
  }, [state.phase, state.secondsLeft]);

  // Time up: whatever was being said stops, and Maya says goodbye.
  useEffect(() => {
    if (state.phase !== 'live' || state.secondsLeft > 0) return;
    const held = call.current;
    if (!held || held.leaving) return;
    const send = (event: object) => held.channel.send(JSON.stringify(event));
    if (held.replying) send({ type: 'response.cancel' });
    const turn = held.flow.timeUp();
    held.replying = true;
    send({
      type: 'response.create',
      response: { instructions: turn.instructions, tool_choice: 'none' },
    });
    held.leaving = 'completed';
    window.setTimeout(() => void end('completed'), GOODBYE_FALLBACK_MS);
  }, [end, state.phase, state.secondsLeft]);

  const toggleMute = useCallback(() => {
    const held = call.current;
    if (!held) return;
    const muted = !state.muted;
    held.microphone.getAudioTracks().forEach((track) => (track.enabled = !muted));
    update({ muted });
  }, [state.muted, update]);

  const leave = useCallback(() => void end('paused'), [end]);
  const resend = useCallback(() => {
    const finished = call.current?.finished;
    if (finished) void upload(finished);
  }, [upload]);

  return { state, toggleMute, leave, resend };
}
