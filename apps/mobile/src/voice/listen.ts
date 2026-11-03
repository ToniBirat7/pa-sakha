import { type DeviceFile, DUMPING_AFTER_MS, quietToEnd } from '@pa-sakha/ts-core'
import { type NativeModule, requireOptionalNativeModule } from 'expo'
import type { RecordingOptions } from 'expo-audio'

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
/** The server takes 60 seconds; stop a little before. */
export const LONGEST_MS = 55_000
/** Input metering poll interval: 40 ms (25 Hz, within the 30 Hz cap from Report 37 / A24). */
export const METER_INTERVAL_MS = 40

/** Peak level above which user speech is detected on Android (dBFS from MediaRecorder.getMaxAmplitude). */
export const MOBILE_SPEECH_THRESHOLD_DB = -15
/** Peak level below which audio is considered silence after speech was heard (dBFS). */
export const MOBILE_SILENCE_THRESHOLD_DB = -22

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

export type Recording = {
  /** Ends the clip and sends it to `onClip`. */
  finish: () => void
  /** Ends the clip and drops it. */
  cancel: () => void
  /** The words given to `onEarly` sound finished: if nothing has been said since, end the clip
   * once the quiet reaches `SETTLED_MS` instead of the whole silence wait. */
  settle: () => void
}

type QuickCaptureRecorder = NativeModule & {
  startRecording?: () => string
  getRecordingStatus?: () => { isRecording: boolean; metering: number; uri: string | null }
  stopRecording?: () => string | null
}

const nativeCapture = requireOptionalNativeModule<QuickCaptureRecorder>('QuickCapture')

type RecorderHandle = {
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
 * clip early. Throws when microphone permission is denied or recording cannot start. */
export async function record(
  level: (value: number) => void,
  onClip: (clip: Clip) => void,
  onEarly: (file: DeviceFile) => void = () => {},
  onLong: () => void = () => {},
): Promise<Recording> {
  if (!(await microphoneAllowed())) {
    const perm = await ExpoAudio?.requestRecordingPermissionsAsync?.()
    if (!perm?.granted) throw new Error('Microphone permission was denied.')
  }
  if (ExpoAudio?.setAudioModeAsync) {
    await ExpoAudio.setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true })
  }
  const recorder = createRecorder()
  await recorder.prepareToRecordAsync()
  recorder.record()

  let ended = false
  let heardSpeech = false
  let sawMetering = false
  let floorDb: number | null = null
  let quietSince = 0
  let early: 'none' | 'delivered' = 'none'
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
    onClip({ file, heardSpeech: heardSpeech || !sawMetering, sameAsEarly })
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
            if (!long && early === 'none' && now - quietSince >= EARLY_MS) {
              const earlyUri = recorder.uri ?? recorder.getStatus().url
              const earlyFile = fileForUri(earlyUri)
              if (earlyFile) {
                early = 'delivered'
                onEarly(earlyFile)
              }
            }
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
        const speechThreshold = Math.max(MOBILE_SPEECH_THRESHOLD_DB, currentFloor + 8)
        const silenceThreshold = Math.max(MOBILE_SILENCE_THRESHOLD_DB, currentFloor + 4)
        if (m >= speechThreshold) {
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
          if (!long && early === 'none' && now - quietSince >= EARLY_MS) {
            const earlyUri = recorder.uri ?? recorder.getStatus().url
            const earlyFile = fileForUri(earlyUri)
            if (earlyFile) {
              early = 'delivered'
              onEarly(earlyFile)
            }
          }
        } else if (heardSpeech) {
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
  maxTimer = setTimeout(() => {
    void end(false)
  }, LONGEST_MS)

  return {
    finish: () => void end(false),
    cancel: () => void end(true),
    settle: () => {
      if (early === 'delivered') settled = true
    },
  }
}
