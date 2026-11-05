import { DUMPING_AFTER_MS, LIVE_LONGEST_MS, quietToEnd } from '@pa-sakha/ts-core'
import pcmWorklet from './pcm-worklet.js?url'

// One recording: the microphone, a level for the light, and the end of speech found by
// silence. The level never goes through React state: it is written to a CSS variable, so the
// page does not render sixty times a second.

/** Silence this long after speech ends the clip, as assistants do (A17, report 35). */
export const SILENCE_MS = 1200
/** Quiet this long after speech: what was said so far is sent to be heard while the rest of the
 * silence is waited out, so the words are back when the clip ends (report 36, step 1). */
export const EARLY_MS = 400
/** No speech this long after the start: nothing is sent (a clip of silence costs a call). */
export const NO_SPEECH_MS = 8000
/** The server takes 60 seconds of a clip; stop a little before. Streamed to the live socket,
 * an utterance may run to `LIVE_LONGEST_MS`. */
export const LONGEST_MS = 55_000
// How often the level is read: about an animation frame, while the tab is in front.
const LOOK_MS = 20

/** `sameAsEarly`: nothing was said after the clip given to `onEarly`, so its words stand. */
export type Clip = { blob: Blob; heardSpeech: boolean; sameAsEarly: boolean }

export type Recording = {
  /** Ends the clip and sends it to `onClip`. */
  finish: () => void
  /** Ends the clip and drops it. */
  cancel: () => void
  /** The words given to `onEarly` sound finished: if nothing has been said since, end the clip
   * once the quiet reaches `SETTLED_MS` instead of the whole silence wait. */
  settle: () => void
}

function recorderType(): string {
  if (typeof MediaRecorder.isTypeSupported !== 'function') return ''
  for (const kind of ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'])
    if (MediaRecorder.isTypeSupported(kind)) return kind
  return ''
}

/** Starts the microphone. `level` gets 0 to 1 about sixty times a second; `onClip` gets the
 * clip when it ends by `finish`, by silence after speech, or at the longest length; `onEarly`
 * gets what was recorded so far at each pause of `EARLY_MS`; `onLong` is told once the person
 * has talked for `DUMPING_AFTER_MS`, from when a pause no longer ends the clip early; `onPcm`,
 * when given, gets the microphone as 100 ms frames of 16 kHz PCM for the live socket, beside
 * the clip, which stays the way back if the socket fails; `onSpeech` is told when speech is
 * first heard, from when those frames may leave the device; `onPause` is told at each pause in
 * a dump, where the socket may hear the stretch said so far. Throws when the microphone cannot
 * be had (denied, missing, or no MediaRecorder). */
export async function record(
  level: (value: number) => void,
  onClip: (clip: Clip) => void,
  onEarly: (blob: Blob) => void = () => {},
  onLong: () => void = () => {},
  onPcm?: (pcm: ArrayBuffer) => void,
  onSpeech: () => void = () => {},
  onPause: () => void = () => {},
): Promise<Recording> {
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined')
    throw new Error('no microphone')
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
  })
  const type = recorderType()
  const recorder = new MediaRecorder(stream, type ? { mimeType: type } : undefined)
  const chunks: Blob[] = []
  let dropped = false
  let heardSpeech = false
  // An early clip asked for (`requestData`), then given; any speech after it makes it stale.
  let early: 'none' | 'asked' | 'given' | 'paused' = 'none'
  // The early clip's words sound finished and nothing was said after them.
  let settled = false
  // The level is read on a timer, not on animation frames: those stop in a hidden tab while
  // the microphone goes on, and the end of speech was never seen (a hidden tab runs the timer
  // at least once a second).
  let timer: ReturnType<typeof setInterval> | undefined
  let context: AudioContext | null = null

  const release = () => {
    clearInterval(timer)
    for (const track of stream.getTracks()) track.stop()
    if (context && context.state !== 'closed') void context.close().catch(() => {})
    level(0)
  }

  const kind = () => recorder.mimeType || type || 'audio/webm'
  recorder.ondataavailable = (event) => {
    if (event.data.size > 0) chunks.push(event.data)
    if (early === 'asked' && recorder.state === 'recording') {
      early = 'given'
      onEarly(new Blob(chunks, { type: kind() }))
    }
  }
  recorder.onstop = () => {
    release()
    if (dropped) return
    onClip({
      blob: new Blob(chunks, { type: kind() }),
      heardSpeech,
      sameAsEarly: early === 'given',
    })
  }
  const end = (drop: boolean) => {
    clearInterval(timer)
    dropped = drop
    if (recorder.state !== 'inactive') recorder.stop()
    else release()
  }

  try {
    context = new AudioContext()
    const analyser = context.createAnalyser()
    analyser.fftSize = 512
    const source = context.createMediaStreamSource(stream)
    source.connect(analyser)
    if (onPcm) await tapPcm(context, source, onPcm)
    const samples = new Uint8Array(analyser.fftSize)
    const started = performance.now()
    let floor = 0.02
    let quietSince = 0
    // When the person began to talk, and whether it has become a dump.
    let spokeSince = 0
    let long = false
    const tick = () => {
      const now = performance.now()
      let rms: number
      if (typeof analyser.getByteTimeDomainData === 'function') {
        analyser.getByteTimeDomainData(samples)
        let sum = 0
        for (const s of samples) sum += ((s - 128) / 128) ** 2
        rms = Math.sqrt(sum / samples.length)
      } else {
        analyser.getByteFrequencyData(samples)
        rms = samples.reduce((a, b) => a + b, 0) / samples.length / 255
      }
      const speaking = rms > Math.max(0.035, floor * 2.5)
      // The room's own noise, learnt while quiet (and in the first moments, unless loud).
      if (!speaking || (now - started < 300 && rms < 0.15)) floor = floor * 0.95 + rms * 0.05
      level(Math.min(1, rms * 6))
      if (speaking) {
        // At its start and again after a pause, so the socket knows a peek is not all of it.
        if (!heardSpeech || early !== 'none') onSpeech()
        heardSpeech = true
        spokeSince ||= now
        if (!long && now - spokeSince >= DUMPING_AFTER_MS) {
          long = true
          onLong()
        }
        quietSince = 0
        early = 'none'
        settled = false
      } else if (heardSpeech) {
        quietSince ||= now
        if (now - quietSince > quietToEnd(now - spokeSince, settled, SILENCE_MS)) return end(false)
        // In a dump no early words are asked for: its pauses are not the end.
        if (long && early === 'none' && now - quietSince > EARLY_MS) {
          early = 'paused'
          onPause()
        } else if (
          !long &&
          early === 'none' &&
          now - quietSince > EARLY_MS &&
          recorder.state === 'recording' &&
          typeof recorder.requestData === 'function'
        ) {
          early = 'asked'
          recorder.requestData()
        }
      } else if (now - started > NO_SPEECH_MS) {
        return end(false)
      }
      if (now - started > (onPcm ? LIVE_LONGEST_MS : LONGEST_MS)) return end(false)
    }
    timer = setInterval(tick, LOOK_MS)
  } catch {
    // No level and no end of speech in this browser: the person ends the clip with a tap.
    heardSpeech = true
    onSpeech()
  }

  recorder.start()
  return {
    finish: () => end(false),
    cancel: () => end(true),
    settle: () => {
      if (early === 'given') settled = true
    },
  }
}

/** Whether the microphone is already allowed, so the home may listen without asking. */
export async function microphoneAllowed(): Promise<boolean> {
  try {
    const status = await navigator.permissions.query({ name: 'microphone' as PermissionName })
    return status.state === 'granted'
  } catch {
    return false
  }
}

/** Frames of 16 kHz PCM from `source`, made on the audio thread (`pcm-worklet.js`). The node
 * goes to the speakers through a gain of zero, so the graph pulls it and nothing is heard. A
 * browser without AudioWorklet gives no frames, and the clip is heard instead. */
async function tapPcm(
  context: AudioContext,
  source: MediaStreamAudioSourceNode,
  onPcm: (pcm: ArrayBuffer) => void,
): Promise<void> {
  if (!context.audioWorklet || typeof AudioWorkletNode === 'undefined') return
  try {
    await context.audioWorklet.addModule(pcmWorklet)
    const node = new AudioWorkletNode(context, 'pcm-16k')
    node.port.onmessage = (event: MessageEvent<ArrayBuffer>) => onPcm(event.data)
    const mute = context.createGain()
    mute.gain.value = 0
    source.connect(node)
    node.connect(mute)
    mute.connect(context.destination)
  } catch {
    // No frames: the clip is heard instead.
  }
}
