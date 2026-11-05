import { type DeviceFile, DUMPING_AFTER_MS, LIVE_LONGEST_MS, quietToEnd } from '@pa-sakha/ts-core'
import { type NativeModule, requireOptionalNativeModule } from 'expo'
import type { AudioStreamBuffer, RecordingOptions } from 'expo-audio'
import { framer, peakDb, RATE } from './pcm'

let ExpoAudio: typeof import('expo-audio') | null = null
try {
  ExpoAudio = require('expo-audio')
} catch {
  ExpoAudio = null
}

/** Silence this long after speech ends the clip, as assistants do (A17, A21, report 35). */
export const SILENCE_MS = 1200
/** Quiet this long after speech: what was said so far is sent to be heard while the rest of the
 * silence is waited out, so the words are back when the clip ends (report 36, step 1, A28). */
export const EARLY_MS = 400
/** No speech this long after the start: nothing is sent (a clip of silence costs a call). */
export const NO_SPEECH_MS = 8000
/** The server takes 60 seconds of a clip; stop a little before. Streamed to the live socket,
 * an utterance may run to `LIVE_LONGEST_MS`. */
export const LONGEST_MS = 55_000
/** Input metering poll interval: 40 ms (25 Hz, within the 30 Hz cap from Report 37 / A24). */
export const METER_INTERVAL_MS = 40

/** The loudest a room may be and still count as a room (dBFS peak, from the recorder's
 * metering or the stream's loudest sample): the first level under it is the floor. */
export const MOBILE_SPEECH_THRESHOLD_DB = -15
/** Speech is this far over the room's floor, and never asked to reach more than
 * `SPEECH_LOWEST_DB`: a soft speaker in a quiet room was never heard when the bar stayed at
 * -15 dBFS whatever the room (report 48 D4). */
export const SPEECH_OVER_FLOOR_DB = 12
export const SPEECH_LOWEST_DB = -35
/** After speech, quiet is this far over the floor at most. */
export const SILENCE_OVER_FLOOR_DB = 6
export const SILENCE_LOWEST_DB = -42

/** Recording preset for Sakha voice: 16 kHz mono AAC at 32 kbps (ADR 0035, A17, A21).
 * On Android, AAC ADTS allows reading mid-stream at pauses without closing the container (A28). */
export const VOICE_RECORDING_OPTIONS: RecordingOptions = {
  extension: '.aac',
  sampleRate: 16000,
  numberOfChannels: 1,
  bitRate: 32000,
  android: {
    extension: '.aac',
    outputFormat: 'aac_adts',
    audioEncoder: 'aac',
    sampleRate: 16000,
  },
  ios: {
    extension: '.m4a',
    outputFormat: 'aac ',
    audioQuality: 64,
    sampleRate: 16000,
    linearPCMBitDepth: 16,
    linearPCMIsBigEndian: false,
    linearPCMIsFloat: false,
  },
  web: {
    mimeType: 'audio/webm',
    bitsPerSecond: 32000,
  },
}

/** `sameAsEarly`: nothing was said after the clip given to `onEarly`, so its words stand. */
export type Clip = { file: DeviceFile | null; heardSpeech: boolean; sameAsEarly: boolean }

/** What the person is shown while they talk: `speech` once, when speech is first heard, and
 * `quiet` with how much of the silence that ends the clip has passed (0 to 1, 0 again when they
 * go on), so the wait is visible instead of a surprise (report 48 D2). */
export type Cues = {
  speech?: () => void
  quiet?: (fraction: number) => void
}

export type Recording = {
  /** Ends the clip and sends it to `onClip`. */
  finish: () => void
  /** Ends the clip and drops it. */
  cancel: () => void
  /** The words given to `onEarly` sound finished: if nothing has been said since, end the clip
   * once the quiet reaches `SETTLED_MS` instead of the whole silence wait. */
  settle: () => void
}

/** The microphone as frames for the live voice socket (docs/architecture/live-voice.md). */
export type Stream = {
  /** About 100 ms of 16 kHz mono 16-bit little-endian PCM. */
  frame: (pcm: ArrayBuffer) => void
  /** A pause of `EARLY_MS` after speech, where a clip would give its early clip. */
  pause: () => void
  /** Speech was first heard: from here the frames may leave the phone. */
  speech: () => void
  /** A pause of `EARLY_MS` in a dump, where the socket may hear the stretch said so far. */
  stretch: () => void
}

type QuickCaptureRecorder = NativeModule & {
  startRecording?: () => string
  getRecordingStatus?: () => { isRecording: boolean; metering: number; uri: string | null }
  stopRecording?: () => string | null
}

const nativeCapture = requireOptionalNativeModule<QuickCaptureRecorder>('QuickCapture')

export type RecorderHandle = {
  prepareToRecordAsync: () => Promise<void>
  record: () => void
  stop: () => Promise<void>
  getStatus: () => { isRecording: boolean; metering?: number; url: string | null }
  uri: string | null
}

function createRecorder(): RecorderHandle {
  if (
    nativeCapture?.startRecording &&
    nativeCapture?.getRecordingStatus &&
    nativeCapture?.stopRecording
  ) {
    let uri: string | null = null
    let isRecording = false
    return {
      prepareToRecordAsync: async () => {},
      record: () => {
        uri = nativeCapture.startRecording?.() ?? null
        isRecording = true
      },
      stop: async () => {
        nativeCapture.stopRecording?.()
        isRecording = false
      },
      getStatus: () => {
        const st = nativeCapture.getRecordingStatus?.()
        if (st) {
          if (st.uri) uri = st.uri
          return { isRecording: st.isRecording, metering: st.metering, url: st.uri }
        }
        return { isRecording, url: uri }
      },
      get uri() {
        return uri
      },
    }
  }

  const Ctor = ExpoAudio?.AudioModule?.AudioRecorder
  if (!Ctor) throw new Error('AudioModule is not available on this device.')
  return new Ctor({
    ...VOICE_RECORDING_OPTIONS,
    ...VOICE_RECORDING_OPTIONS.android,
    isMeteringEnabled: true,
  }) as unknown as RecorderHandle
}

/** The microphone through `expo-audio`'s AudioStream, as a recorder with no file: its
 * metering is each buffer's loudest sample, held until the next buffer, the way Android's
 * recorder reports the loudest since it was last asked. 16 kHz mono is asked for; the rate each
 * buffer says it has is the one resampled from. */
function createStreamRecorder(
  onFrame: (pcm: ArrayBuffer) => void,
  audioSource?: 'voice_communication',
): RecorderHandle {
  const Ctor = ExpoAudio?.AudioModule?.AudioStream
  if (!Ctor) throw new Error('AudioStream is not available on this device.')
  const stream = new Ctor({
    sampleRate: RATE,
    channels: 1,
    encoding: 'int16',
    ...(audioSource ? { audioSource } : {}),
  })
  const toFrames = framer(onFrame)
  let running = false
  let metering = -160
  let fresh = false
  const listening = stream.addListener('audioStreamBuffer', (buffer: AudioStreamBuffer) => {
    if (!running) return
    const db = peakDb(buffer.data)
    metering = fresh ? Math.max(metering, db) : db
    fresh = true
    toFrames(buffer)
  })
  return {
    prepareToRecordAsync: async () => {
      running = true
      try {
        await stream.start()
      } catch (e) {
        // The microphone held elsewhere: nothing of this stream may stay behind.
        running = false
        listening.remove()
        stream.release()
        throw e
      }
    },
    record: () => {},
    stop: async () => {
      running = false
      listening.remove()
      try {
        stream.stop()
      } finally {
        stream.release()
      }
    },
    getStatus: () => {
      fresh = false
      return { isRecording: running, metering, url: null }
    },
    uri: null,
  }
}

function fileForUri(uri: string | null): DeviceFile | null {
  if (!uri) return null
  if (uri.endsWith('.ogg')) {
    return {
      uri,
      name: 'voice.ogg',
      type: 'audio/ogg',
    }
  }
  if (uri.endsWith('.aac')) {
    return {
      uri,
      name: 'voice.aac',
      type: 'audio/aac',
    }
  }
  return {
    uri,
    name: 'voice.m4a',
    type: 'audio/mp4',
  }
}

function dBToLevel(metering: number | undefined, floorDb = -30): number {
  if (metering === undefined || Number.isNaN(metering)) return 0.35
  if (metering <= -100) return 0
  const base = Math.min(-18, floorDb + 3)
  if (metering <= base) return 0
  return Math.max(0, Math.min(1, (metering - base) / Math.max(10, -base)))
}

/** Whether the microphone is already allowed, so the voice home may listen without asking. */
export async function microphoneAllowed(): Promise<boolean> {
  try {
    const query = ExpoAudio?.getRecordingPermissionsAsync
    if (!query) return true
    const perm = await query()
    return Boolean(perm?.granted)
  } catch {
    return false
  }
}

/** Asks for microphone permission when the person taps Allow on the first-run screen. */
export async function askMicrophone(): Promise<boolean> {
  try {
    const perm = await ExpoAudio?.requestRecordingPermissionsAsync?.()
    return Boolean(perm?.granted)
  } catch {
    return false
  }
}

/** Starts the microphone. `level` gets 0 to 1 without touching React state; `onClip` gets the
 * clip when it ends by `finish`, by silence after speech, by no-speech timeout, or at the
 * longest length; `onEarly` gets the recording so far at each pause of `EARLY_MS`; `onLong` is
 * told once the person has talked for `DUMPING_AFTER_MS`, from when a pause no longer ends the
 * clip early. With `stream` the microphone is streamed instead (Android allows one capture at
 * a time, so there is no clip beside it): its frames go to `stream.frame`, a pause goes to
 * `stream.pause` in place of `onEarly`, and `onClip` gets no file. Throws when microphone
 * permission is denied or recording cannot start. */
export async function record(
  level: (value: number) => void,
  onClip: (clip: Clip) => void,
  onEarly: (file: DeviceFile) => void = () => {},
  onLong: () => void = () => {},
  stream?: Stream,
  from?: Watcher,
  cues?: Cues,
): Promise<Recording> {
  if (!(await microphoneAllowed())) {
    const perm = await ExpoAudio?.requestRecordingPermissionsAsync?.()
    if (!perm?.granted) throw new Error('Microphone permission was denied.')
  }
  if (ExpoAudio?.setAudioModeAsync) {
    await ExpoAudio.setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true })
  }
  // After someone talked over Sakha (A-96) the watcher's microphone, still open, is this
  // listen's, with everything said since the start of it; a clip cannot take it, so the watcher
  // lets go first and the clip starts after.
  const adopted = stream && from ? from.handOver(stream.frame) : null
  if (!adopted) await from?.stop()
  const recorder = adopted ?? (stream ? createStreamRecorder(stream.frame) : createRecorder())
  if (!adopted) {
    await recorder.prepareToRecordAsync()
    recorder.record()
  }

  let ended = false
  let heardSpeech = false
  let sawMetering = false
  let floorDb: number | null = null
  let quietSince = 0
  let early: 'none' | 'delivered' | 'paused' = 'none'
  let settled = false
  // When the person began to talk, and whether it has become a dump.
  let spokeSince = 0
  let long = false
  const started = Date.now()
  let meterTimer: ReturnType<typeof setInterval> | null = null
  let noSpeechTimer: ReturnType<typeof setTimeout> | null = null
  let maxTimer: ReturnType<typeof setTimeout> | null = null

  const clearTimers = () => {
    if (meterTimer) {
      clearInterval(meterTimer)
      meterTimer = null
    }
    if (noSpeechTimer) {
      clearTimeout(noSpeechTimer)
      noSpeechTimer = null
    }
    if (maxTimer) {
      clearTimeout(maxTimer)
      maxTimer = null
    }
    level(0)
  }

  const end = async (drop: boolean) => {
    if (ended) return
    ended = true
    clearTimers()
    try {
      await recorder.stop()
    } catch {
      // Ignore stop errors if recorder already stopped.
    }
    if (drop) return
    const uri = recorder.uri ?? recorder.getStatus().url
    const file = fileForUri(uri)
    const sameAsEarly = early === 'delivered'
    cues?.quiet?.(0)
    onClip({ file, heardSpeech: heardSpeech || !sawMetering, sameAsEarly })
  }

  // How much of the quiet that would end the clip has passed.
  const waited = (now: number) =>
    quietSince === 0
      ? 0
      : Math.min(1, (now - quietSince) / quietToEnd(now - spokeSince, settled, SILENCE_MS))

  // At a pause: what was said so far, to be heard while the rest of the silence is waited out.
  const giveEarly = () => {
    if (stream) {
      early = 'delivered'
      stream.pause()
      return
    }
    const earlyUri = recorder.uri ?? recorder.getStatus().url
    const earlyFile = fileForUri(earlyUri)
    if (earlyFile) {
      early = 'delivered'
      onEarly(earlyFile)
    }
  }

  // In a dump no early words are asked for (its pauses are not the end); the socket may hear
  // the stretch said so far.
  const atPause = () => {
    if (!long) return giveEarly()
    early = 'paused'
    stream?.stretch()
  }

  const poll = () => {
    if (ended) return
    try {
      const st = recorder.getStatus()
      if (!st.isRecording) return
      const m = st.metering
      const now = Date.now()
      level(dBToLevel(m, floorDb ?? -30))
      if (m !== undefined && !Number.isNaN(m)) {
        sawMetering = true
        if (m <= -100) {
          if (heardSpeech) {
            if (quietSince === 0) quietSince = now
            else if (now - quietSince >= quietToEnd(now - spokeSince, settled, SILENCE_MS)) {
              void end(false)
              return
            }
            cues?.quiet?.(waited(now))
            if (early === 'none' && now - quietSince >= EARLY_MS) atPause()
          } else if (now - started >= NO_SPEECH_MS) {
            void end(false)
            return
          }
          return
        }
        if (floorDb === null && m < MOBILE_SPEECH_THRESHOLD_DB) {
          floorDb = m
        }
        const currentFloor = floorDb ?? -30
        const speechThreshold = Math.max(SPEECH_LOWEST_DB, currentFloor + SPEECH_OVER_FLOOR_DB)
        const silenceThreshold = Math.max(SILENCE_LOWEST_DB, currentFloor + SILENCE_OVER_FLOOR_DB)
        if (m >= speechThreshold) {
          // At its start and again after a pause, so the socket knows a peek is not all of it.
          if (!heardSpeech || early !== 'none') stream?.speech()
          if (!heardSpeech) cues?.speech?.()
          else if (quietSince !== 0) cues?.quiet?.(0)
          heardSpeech = true
          spokeSince ||= now
          if (!long && now - spokeSince >= DUMPING_AFTER_MS) {
            long = true
            onLong()
          }
          quietSince = 0
          early = 'none'
          settled = false
          if (noSpeechTimer) {
            clearTimeout(noSpeechTimer)
            noSpeechTimer = null
          }
        } else if (heardSpeech && m < silenceThreshold) {
          if (quietSince === 0) {
            quietSince = now
          } else if (now - quietSince >= quietToEnd(now - spokeSince, settled, SILENCE_MS)) {
            void end(false)
            return
          }
          cues?.quiet?.(waited(now))
          if (early === 'none' && now - quietSince >= EARLY_MS) atPause()
        } else if (heardSpeech) {
          if (quietSince !== 0) cues?.quiet?.(0)
          quietSince = 0
        } else {
          floorDb = currentFloor * 0.85 + m * 0.15
          if (now - started >= NO_SPEECH_MS) {
            void end(false)
            return
          }
        }
      }
    } catch {
      // Ignore transient status polling errors.
    }
  }

  poll()
  meterTimer = setInterval(poll, METER_INTERVAL_MS)
  noSpeechTimer = setTimeout(() => {
    if (!heardSpeech) void end(false)
  }, NO_SPEECH_MS)
  maxTimer = setTimeout(
    () => {
      void end(false)
    },
    stream ? LIVE_LONGEST_MS : LONGEST_MS,
  )

  return {
    finish: () => void end(false),
    cancel: () => void end(true),
    settle: () => {
      if (early === 'delivered') settled = true
    },
  }
}

/** Speech this long over the threshold while Sakha speaks stops it (A-96 barge-in). */
export const BARGE_MS = 250
/** The frames before it is heard that start the utterance, so the first word is not lost. */
export const LEAD_FRAMES = 6
/** How far over the room's level counts as someone talking over Sakha: stricter than when
 * listening, since what is left of Sakha's own voice after the echo canceller is heard too. */
const BARGE_OVER_FLOOR_DB = 14

/** The microphone watching while Sakha speaks. */
export type Watcher = {
  /** Lets the microphone go. */
  stop: () => Promise<void>
  /** After someone talked over Sakha: the microphone, still open, for the listen that follows,
   * so nothing said while it starts is lost (Android gives an app one capture at a time, and a
   * microphone closed and opened again missed the words said meanwhile). Every frame from the
   * start of what was said goes to `onFrame` first, then each as it comes; null once stopped. */
  handOver: (onFrame: (pcm: ArrayBuffer) => void) => RecorderHandle | null
}

/** Watches the microphone while Sakha speaks, through Android's `voice_communication` source,
 * where the phone's echo canceller and noise suppressor run (A-96; read from the founder's phone's
 * `audio_effects.xml`, 2026-11-04); `onSpeech` is told once when someone talks over it. Until
 * then only the last `LEAD_FRAMES` frames are kept, which hold the start of what was said; from
 * then on every frame, until the listen takes them (`Watcher.handOver`). Nothing is sent.
 * Resolves to the watcher, or null when the microphone cannot be had. */
export async function watchForSpeech(
  onSpeech: (watcher: Watcher) => void,
): Promise<Watcher | null> {
  if (!(await microphoneAllowed())) return null
  const kept: ArrayBuffer[] = []
  let told = false
  let sink: ((pcm: ArrayBuffer) => void) | null = null
  let recorder: RecorderHandle
  try {
    recorder = createStreamRecorder((pcm) => {
      if (sink) return sink(pcm)
      kept.push(pcm)
      if (!told && kept.length > LEAD_FRAMES) kept.shift()
    }, 'voice_communication')
    await recorder.prepareToRecordAsync()
    recorder.record()
  } catch {
    return null
  }
  let floorDb: number | null = null
  let loudSince = 0
  let stopped = false
  const watcher: Watcher = {
    stop: async () => {
      if (stopped) return
      stopped = true
      clearInterval(timer)
      try {
        await recorder.stop()
      } catch {
        // already stopped
      }
    },
    handOver: (onFrame) => {
      if (stopped) return null
      stopped = true
      clearInterval(timer)
      for (const pcm of kept.splice(0)) onFrame(pcm)
      sink = onFrame
      return recorder
    },
  }
  const timer = setInterval(() => {
    if (told) return
    const m = recorder.getStatus().metering
    if (m === undefined || Number.isNaN(m)) return
    const now = Date.now()
    if (floorDb === null && m > -100 && m < MOBILE_SPEECH_THRESHOLD_DB) floorDb = m
    if (m < Math.max(MOBILE_SPEECH_THRESHOLD_DB, (floorDb ?? -30) + BARGE_OVER_FLOOR_DB)) {
      loudSince = 0
      return
    }
    loudSince ||= now
    if (now - loudSince >= BARGE_MS) {
      told = true
      onSpeech(watcher)
    }
  }, METER_INTERVAL_MS)
  return watcher
}

/** The open microphone of Talk (A-99, docs/architecture/talk.md). */
export type Microphone = {
  /** How loud it is now, 0 to 1, for the wave. */
  level: () => number
  stop: () => Promise<void>
}

/** Opens the microphone for Talk through Android's `voice_communication` source, whose echo
 * cancelling keeps Sakha's own voice out of what is heard; every frame goes to `onFrame` as it
 * comes. Throws when microphone permission is denied or it cannot start. */
export async function openMicrophone(onFrame: (pcm: ArrayBuffer) => void): Promise<Microphone> {
  if (!(await microphoneAllowed())) {
    const perm = await ExpoAudio?.requestRecordingPermissionsAsync?.()
    if (!perm?.granted) throw new Error('Microphone permission was denied.')
  }
  if (ExpoAudio?.setAudioModeAsync) {
    await ExpoAudio.setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true })
  }
  const recorder = createStreamRecorder(onFrame, 'voice_communication')
  await recorder.prepareToRecordAsync()
  recorder.record()
  return {
    level: () => dBToLevel(recorder.getStatus().metering),
    stop: () => recorder.stop(),
  }
}
