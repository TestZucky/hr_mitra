import { useCallback, useEffect, useRef, useState } from 'react';
import type { StartedInterview } from '@/types';
import {
  QuestionCursor,
  RECORDING_BITS_PER_SECOND,
  TIME_UP_INSTRUCTIONS,
  GOODBYE,
  greetingInstructions,
  MAX_NUDGES,
  NOT_FINISHED,
  SILENCE_INSTRUCTIONS,
  SILENCE_MS,
  WAIT_FOR_READY,
  recordingType,
} from './callRules';

/**
 * The call itself (D21), between this browser and OpenAI's realtime model —
 * nothing of ours is in the audio path.
 *
 * - **WebRTC** carries the voices both ways; a data channel carries the
 *   model's events. The model hears the candidate, answers, and is interrupted
 *   the moment they speak — that is the model's own turn-taking.
 * - **The questions stay ours.** The model asks for each one through a tool,
 *   and this answers it from the list the server froze, in order.
 * - **Two recordings**: the whole call, for the HR to listen to, and the
 *   candidate's voice alone, which the server transcribes and scores — never
 *   anything this page could type.
 * - **Five minutes at most**, counted here; at zero the model says goodbye.
 *
 * A call ends one of three ways: **completed** (the model says so, or time is
 * up) and the recording is sent; **paused** (not a good time, or the line
 * dropped) and nothing is sent — the link still works; or **failed**.
 */

export type CallPhase =
  'connecting' | 'live' | 'closing' | 'sending' | 'done' | 'paused' | 'failed';

export interface CallState {
  phase: CallPhase;
  secondsLeft: number;
  /** The question being answered, by number from 1, and its words. */
  question: { number: number; of: number; text: string } | null;
  speaking: 'agent' | 'candidate' | null;
  error: string | null;
}

export interface CallApi {
  state: CallState;
  /** Stop now without using the link up. */
  pause: () => void;
  /** Send the finished recording again, after a failed send. */
  resend: () => void;
}

type Send = (recording: { call: Blob; microphone: Blob; questionMarks: number[] }) => Promise<void>;

const REALTIME_CALLS = 'https://api.openai.com/v1/realtime/calls';
// Long enough for the goodbye to be heard before the line closes.
const GOODBYE_MS = 4000;

export function useInterviewCall(started: StartedInterview, send: Send): CallApi {
  const [state, setState] = useState<CallState>({
    phase: 'connecting',
    secondsLeft: started.maxSeconds,
    question: null,
    speaking: null,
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
    cursor: QuestionCursor;
    ending: boolean;
    // Whether the candidate has said anything yet — the first question waits
    // for them to answer the greeting's "are you ready?".
    heard: boolean;
    // The pending check-in after a silence, and how many in a row so far.
    quiet: number | undefined;
    nudges: number;
    // Set once the call is to end: it hangs up when the goodbye has been heard.
    leaving: 'completed' | 'paused' | null;
    // Whether the goodbye itself has started playing — only its own end hangs up.
    sayingGoodbye: boolean;
    finished: { call: Blob; microphone: Blob; questionMarks: number[] } | null;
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
    async (recording: { call: Blob; microphone: Blob; questionMarks: number[] }) => {
      update({ phase: 'sending', error: null });
      try {
        await send(recording);
        update({ phase: 'done' });
      } catch {
        update({
          phase: 'failed',
          error: 'Your interview could not be saved. Check your connection and try again.',
        });
      }
    },
    [send, update],
  );

  /** Stop both recorders and hand back what they made. */
  const stopRecording = useCallback(async (): Promise<[Blob, Blob] | null> => {
    const held = call.current;
    if (!held) return null;
    const stopped = held.recorders.map(
      (recorder, index) =>
        new Promise<Blob>((resolve) => {
          recorder.onstop = () =>
            resolve(new Blob(held.chunks[index], { type: recorder.mimeType.split(';')[0] }));
          if (recorder.state !== 'inactive') recorder.stop();
          else resolve(new Blob(held.chunks[index], { type: recorder.mimeType.split(';')[0] }));
        }),
    );
    const [whole, candidate] = await Promise.all(stopped);
    return [whole, candidate];
  }, []);

  const end = useCallback(
    async (outcome: 'completed' | 'paused', delayMs = 0) => {
      const held = call.current;
      if (!held || held.ending) return;
      held.ending = true;
      update({ phase: 'closing', speaking: null });
      if (delayMs) await new Promise((resolve) => setTimeout(resolve, delayMs));
      const recorded = await stopRecording();
      release();
      // A call that never reached a question has nothing to score.
      if (outcome === 'paused' || !recorded || held.cursor.count === 0) {
        update({ phase: 'paused' });
        return;
      }
      held.finished = {
        call: recorded[0],
        microphone: recorded[1],
        questionMarks: held.cursor.marks,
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
        // The interviewer's voice joins the recording of the whole call.
        context.createMediaStreamSource(remote).connect(mixed);
      };
      microphone.getTracks().forEach((track) => pc.addTrack(track, microphone));
      pc.onconnectionstatechange = () => {
        if (pc.connectionState === 'failed' || pc.connectionState === 'disconnected') {
          void end('paused');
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
        startedAt: 0,
        cursor: new QuestionCursor(started.questions, {
          opening: started.opening,
          closing: started.closing,
          notes: started.notes,
        }),
        ending: false,
        heard: false,
        quiet: undefined,
        nudges: 0,
        leaving: null,
        sayingGoodbye: false,
        finished: null,
      };

      const sendEvent = (event: object) => channel.send(JSON.stringify(event));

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
        // The interviewer speaks first, and says the greeting it was given.
        sendEvent({
          type: 'response.create',
          response: { instructions: greetingInstructions(started.greeting), tool_choice: 'none' },
        });
      };

      channel.onmessage = (message) => {
        const held = call.current;
        if (!held) return;
        const event = JSON.parse(String(message.data)) as {
          type: string;
          name?: string;
          call_id?: string;
          arguments?: string;
        };
        switch (event.type) {
          case 'output_audio_buffer.started':
            window.clearTimeout(held.quiet);
            if (held.leaving) held.sayingGoodbye = true;
            update({ speaking: 'agent' });
            break;
          case 'output_audio_buffer.stopped':
            update({ speaking: null });
            if (held.leaving) {
              if (held.sayingGoodbye) void end(held.leaving, 600);
              break;
            }
            // A candidate who says nothing is checked in on, gently — twice at
            // most in a row, and never while the call is ending.
            window.clearTimeout(held.quiet);
            if (held.nudges < MAX_NUDGES && !held.ending) {
              held.quiet = window.setTimeout(() => {
                held.nudges += 1;
                sendEvent({
                  type: 'response.create',
                  response: { instructions: SILENCE_INSTRUCTIONS, tool_choice: 'none' },
                });
              }, SILENCE_MS);
            }
            break;
          case 'input_audio_buffer.speech_stopped':
            update({ speaking: null });
            break;
          case 'input_audio_buffer.speech_started':
            held.heard = true;
            held.nudges = 0;
            window.clearTimeout(held.quiet);
            update({ speaking: 'candidate' });
            break;
          case 'response.function_call_arguments.done': {
            if (event.name === 'next_question' && !held.heard) {
              // Asked before the candidate has said they are ready: told to
              // wait, and no reply is asked for — the candidate speaking next
              // is what brings the interviewer back.
              sendEvent({
                type: 'conversation.item.create',
                item: {
                  type: 'function_call_output',
                  call_id: event.call_id,
                  output: JSON.stringify({ wait: WAIT_FOR_READY }),
                },
              });
            } else if (event.name === 'next_question') {
              const answer = held.cursor.next(performance.now() - held.startedAt);
              if ('question' in answer) {
                update({
                  question: { number: answer.number, of: answer.of, text: answer.question },
                });
              }
              // The words only: told "7 of 7", the model decided the interview
              // was over and skipped the budget and the closing.
              const spoken = 'question' in answer ? { question: answer.question } : answer;
              sendEvent({
                type: 'conversation.item.create',
                item: {
                  type: 'function_call_output',
                  call_id: event.call_id,
                  output: JSON.stringify(spoken),
                },
              });
              // **Tools off for this reply**: what was just handed over is to be
              // said, and then the candidate answers. Left on, the model was
              // measured chaining the next tool without speaking — skipping the
              // budget and the closing altogether.
              sendEvent({ type: 'response.create', response: { tool_choice: 'none' } });
            } else if (event.name === 'end_interview') {
              const reason = (JSON.parse(event.arguments ?? '{}') as { reason?: string }).reason;
              if (reason === 'completed' && !held.cursor.finished) {
                // Not finished until the closing has been handed over.
                sendEvent({
                  type: 'conversation.item.create',
                  item: {
                    type: 'function_call_output',
                    call_id: event.call_id,
                    output: JSON.stringify({ not_yet: NOT_FINISHED }),
                  },
                });
                sendEvent({ type: 'response.create' });
              } else {
                // The goodbye is said, and heard, before the line closes — it
                // was measured hanging up without one.
                held.leaving = reason === 'completed' ? 'completed' : 'paused';
                sendEvent({
                  type: 'conversation.item.create',
                  item: {
                    type: 'function_call_output',
                    call_id: event.call_id,
                    output: JSON.stringify({ say: GOODBYE }),
                  },
                });
                sendEvent({ type: 'response.create', response: { tool_choice: 'none' } });
                const leaving = held.leaving;
                window.setTimeout(() => void end(leaving), GOODBYE_MS * 3);
              }
            }
            break;
          }
        }
      };

      const offer = await pc.createOffer();
      await pc.setLocalDescription(offer);
      const answer = await fetch(`${REALTIME_CALLS}?model=${encodeURIComponent(started.model)}`, {
        method: 'POST',
        body: offer.sdp,
        headers: {
          Authorization: `Bearer ${started.clientSecret}`,
          'Content-Type': 'application/sdp',
        },
      });
      if (!answer.ok) throw new Error(`realtime ${answer.status}`);
      await pc.setRemoteDescription({ type: 'answer', sdp: await answer.text() });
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

  useEffect(() => {
    if (state.phase !== 'live' || state.secondsLeft > 0) return;
    const held = call.current;
    if (!held) return;
    held.channel.send(
      JSON.stringify({ type: 'response.create', response: { instructions: TIME_UP_INSTRUCTIONS } }),
    );
    void end('completed', GOODBYE_MS * 2);
  }, [end, state.phase, state.secondsLeft]);

  const pause = useCallback(() => void end('paused'), [end]);
  const resend = useCallback(() => {
    const finished = call.current?.finished;
    if (finished) void upload(finished);
  }, [upload]);

  return { state, pause, resend };
}
