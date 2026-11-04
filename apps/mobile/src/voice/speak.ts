import { type CloudSaid, type Sentence, sentencesFrom, voiceLangForText } from '@pa-sakha/ts-core'
import type { Voice as SpeechVoice } from 'expo-speech'

let Speech: typeof import('expo-speech') | null = null
try {
  Speech = require('expo-speech')
} catch {
  Speech = null
}

let ExpoAudio: typeof import('expo-audio') | null = null
try {
  ExpoAudio = require('expo-audio')
} catch {
  ExpoAudio = null
}

let FileSystem: typeof import('expo-file-system') | null = null
try {
  FileSystem = require('expo-file-system')
} catch {
  FileSystem = null
}

let cachedVoices: SpeechVoice[] | null = null
// After a stream that did not play (refused, or no sound in time), sentences are asked for whole
// for this long, as the server rests a voice that said nothing (`speaking.create_streamer`), so a
// voice or a player that cannot stream costs one wait and not one a sentence.
export const STREAMS_REST_MS = 120_000
let streamsRestUntil = 0

/** For tests: this phone has not lately failed to play a stream. */
export function streamsPlayAgain(): void {
  streamsRestUntil = 0
}

/** Asks the system for its voice list early. */
export async function warmVoices(): Promise<void> {
  if (!Speech) {
    cachedVoices = []
    return
  }
  try {
    cachedVoices = await Speech.getAvailableVoicesAsync()
  } catch {
    cachedVoices = []
  }
}

/** Filters voices from Speech.getAvailableVoicesAsync() to only include on-device voices.
 * Google TTS names local voices with "...-local", whereas "...-network" voices send the text
 * to Google servers. Returns null if no local voice matches the target language. */
export function pickDeviceVoice(
  voices: readonly SpeechVoice[],
  lang: 'ne-NP' | 'en-US',
): SpeechVoice | null {
  const isDeviceVoice = (v: SpeechVoice) => !v.identifier.toLowerCase().includes('network')
  const localVoices = voices.filter(isDeviceVoice)
  const wanted = lang === 'ne-NP' ? ['ne', 'hi'] : ['en-in', 'en']
  for (const prefix of wanted) {
    const found = localVoices.find((v) =>
      v.language.toLowerCase().replace('_', '-').startsWith(prefix),
    )
    if (found) return found
  }
  return null
}

export type Speaking = {
  /** Stops at once; `onEnd` is not called. */
  stop: () => void
}

export type Voice = Speaking & {
  /** Queues a sentence; it is said after the ones before it. */
  add: (sentence: Sentence) => void
  /** Drops what is queued and stops the sentence being said; more may be added. */
  hush: () => void
  /** No more sentences: `onEnd` follows the last one. */
  close: () => void
}

/** Asks the server's voice for one sentence (`cloudSpeech`); null audio means the device says
 * it, and `off` that later sentences need not ask. */
/** `waiting`: nothing is said or queued before this sentence, so the person waits on its
 * first sound and it may be streamed; later ones are asked for whole, ahead of their turn. */
export type Cloud = (text: string, signal: AbortSignal, waiting?: boolean) => Promise<CloudSaid>

/** The bytes of `blob`. React Native's `Blob` has no `arrayBuffer` (0.86), so on a phone they
 * are read through its `FileReader`, which has `readAsArrayBuffer`. */
export function bytesOf(blob: Blob): Promise<ArrayBuffer> {
  if (typeof blob.arrayBuffer === 'function') return blob.arrayBuffer()
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onloadend = () =>
      reader.result instanceof ArrayBuffer ? resolve(reader.result) : reject(reader.error)
    reader.readAsArrayBuffer(blob)
  })
}

/** The words of `text`, each with where it starts. */
function wordStarts(text: string): number[] {
  return [...text.matchAll(/\S+/g)].map((m) => m.index ?? 0)
}

/** A queue of sentences said through the server's voice (Gemini under A-92, A34) when `cloud`
 * is given and has one, else by a voice on this device for its own script; a sentence with
 * neither is skipped and `onSkip` called. `onWord` gets the character offset in the whole
 * reply of the word being said (from boundary events, or audio progress share where none exist). */
export function openVoice(
  onWord: (at: number) => void,
  onEnd: () => void,
  onSkip: () => void = () => {},
  cloud?: Cloud,
): Voice {
  type Part = Sentence & { audio: Promise<CloudSaid> | null; again?: boolean }
  const queue: Part[] = []
  let asking = cloud ? new AbortController() : null
  let activePlayer: { pause?: () => void; release?: () => void; remove?: () => void } | null = null
  let activeTempFile: { delete?: () => void } | null = null
  let activeSub: { remove?: () => void } | null = null
  let busy = false
  // Once a reply is in Sakha's voice it stays in it: a sentence the server did not say is asked
  // for once more before the device's voice says it, which sounded like a second speaker.
  let spokeCloud = false
  let closed = false
  let stopped = false
  let round = 0

  const quiet = () => {
    asking?.abort()
    if (asking) asking = new AbortController()
    activeSub?.remove?.()
    activeSub = null
    if (activePlayer) {
      try {
        activePlayer.pause?.()
        activePlayer.release?.()
        activePlayer.remove?.()
      } catch {}
      activePlayer = null
    }
    if (activeTempFile) {
      try {
        activeTempFile.delete?.()
      } catch {}
      activeTempFile = null
    }
    try {
      if (Speech) void Speech.stop()
    } catch {}
  }

  const onDevice = async (part: Part) => {
    if (stopped) return
    if (!cachedVoices) {
      try {
        cachedVoices = Speech ? await Speech.getAvailableVoicesAsync() : []
      } catch {
        cachedVoices = []
      }
    }
    if (stopped) return
    const voice = pickDeviceVoice(cachedVoices, voiceLangForText(part.text))
    if (!voice || !Speech) {
      onSkip()
      busy = false
      next()
      return
    }
    busy = true
    const mine = round
    try {
      Speech.speak(part.text, {
        voice: voice.identifier,
        language: voice.language,
        onStart: () => {
          if (!stopped && mine === round) onWord(part.at)
        },
        onBoundary: (event: unknown) => {
          if (stopped || mine !== round) return
          const boundary = event as { charIndex?: number } | null
          if (typeof boundary?.charIndex === 'number') {
            onWord(part.at + boundary.charIndex)
          }
        },
        onDone: () => {
          busy = false
          if (mine === round) next()
        },
        onStopped: () => {
          busy = false
        },
        onError: () => {
          busy = false
          if (mine === round) next()
        },
      })
    } catch {
      busy = false
      if (mine === round) next()
    }
  }

  // Characters a voice says a second, for a streamed sentence whose length is not known yet.
  const CHARS_A_SECOND = 14
  const LONGEST_SENTENCE_S = 600
  // A stream with no sound by now is taken as one that could not be opened: its first sound
  // comes after about 1.1 s (report 43 section 11), and the whole sentence after about 3.3 s.
  const STREAM_OPENS_MS = 5000

  const play = async (part: Part, got: CloudSaid) => {
    const mine = round
    try {
      let tempFile: { uri: string; delete?: () => void } | null = null
      let uri = got.url ?? ''
      const audio = got.audio as Blob

      if (!uri && FileSystem?.Paths?.cache && FileSystem.File) {
        const buffer = await bytesOf(audio)
        const bytes = new Uint8Array(buffer)
        // Gemini's voices answer MP3 since 2026-11-03 (report 42); WAV from older ones.
        const ext = audio.type === 'audio/mpeg' ? 'mp3' : 'wav'
        const name = `speech_${Date.now()}_${Math.random().toString(36).slice(2)}.${ext}`
        const f = new FileSystem.File(FileSystem.Paths.cache, name)
        f.write(bytes)
        tempFile = f
        uri = f.uri
      }

      if (!uri && typeof FileReader !== 'undefined') {
        uri = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader()
          reader.onloadend = () => resolve(reader.result as string)
          reader.onerror = reject
          reader.readAsDataURL(audio)
        })
      }

      if (stopped || mine !== round) {
        try {
          tempFile?.delete?.()
        } catch {}
        return
      }

      if (!ExpoAudio?.createAudioPlayer || !uri) {
        void onDevice(part)
        return
      }

      // A streamed sentence is opened as it is made, with the sign-in (report 43, step 4).
      const player = ExpoAudio.createAudioPlayer(
        got.url ? { uri, ...(got.headers ? { headers: got.headers } : {}) } : uri,
      )
      spokeCloud = true
      activePlayer = player
      activeTempFile = tempFile
      const starts = wordStarts(part.text)
      let said = -1

      const cleanup = () => {
        activeSub?.remove?.()
        activeSub = null
        try {
          player.pause?.()
          player.release?.()
          player.remove?.()
        } catch {}
        try {
          tempFile?.delete?.()
        } catch {}
        if (activePlayer === player) activePlayer = null
        if (activeTempFile === tempFile) activeTempFile = null
      }

      // A stream that cannot be opened (refused, or the sign-in out of date) is asked for once
      // more, whole, as a sentence the server did not say is, so the reply stays in one voice.
      let begun = false
      const failed = () => {
        if (stopped || mine !== round || activePlayer !== player) return
        cleanup()
        if (got.url) streamsRestUntil = Date.now() + STREAMS_REST_MS
        if (got.url && !part.again && cloud && asking) {
          queue.unshift({ ...part, again: true, audio: cloud(part.text, asking.signal, false) })
          next()
          return
        }
        void onDevice(part)
      }
      const opening = got.url ? setTimeout(() => begun || failed(), STREAM_OPENS_MS) : null

      const sub = player.addListener?.('playbackStatusUpdate', (status: unknown) => {
        if (stopped || mine !== round || activePlayer !== player) return
        const st = status as {
          duration?: number
          currentTime?: number
          didJustFinish?: boolean
          error?: string | null
        } | null
        if (st?.error) {
          if (opening) clearTimeout(opening)
          failed()
          return
        }
        if ((st?.currentTime ?? 0) > 0) begun = true
        // A stream's WAV gives no length (its player reads it as a day): estimated from the text.
        const length =
          st?.duration && st.duration > 0 && st.duration < LONGEST_SENTENCE_S
            ? st.duration
            : part.text.length / CHARS_A_SECOND
        if (typeof st?.currentTime === 'number' && length > 0) {
          const share = st.currentTime / length
          while (said + 1 < starts.length && (starts[said + 1] ?? 0) <= share * part.text.length) {
            said += 1
            onWord(part.at + (starts[said] ?? 0))
          }
        }
        if (st?.didJustFinish) {
          if (opening) clearTimeout(opening)
          cleanup()
          busy = false
          next()
        }
      })
      activeSub = sub

      player.play()
    } catch {
      if (mine === round) {
        void onDevice(part)
      }
    }
  }

  function next() {
    if (stopped) return
    const part = queue.shift()
    if (!part) {
      busy = false
      if (closed && !stopped) onEnd()
      return
    }
    busy = true
    if (!part.audio) {
      void onDevice(part)
      return
    }
    const mine = round
    part.audio.then(
      (got) => {
        if (stopped || mine !== round) return
        if (got.url || (got.audio && got.audio.size > 0)) {
          void play(part, got)
          return
        }
        if (spokeCloud && !part.again && cloud && asking && !got.off) {
          queue.unshift({ ...part, again: true, audio: cloud(part.text, asking.signal) })
          next()
          return
        }
        if (got.off) cloud = undefined
        void onDevice(part)
      },
      () => {
        if (stopped || mine !== round) return
        void onDevice(part)
      },
    )
  }

  return {
    add: (sentence: Sentence) => {
      if (stopped || !sentence.text.trim()) return
      const waiting = !busy && queue.length === 0 && Date.now() >= streamsRestUntil
      const audio = cloud && asking ? cloud(sentence.text, asking.signal, waiting) : null
      queue.push({ ...sentence, audio })
      if (!busy) next()
    },
    hush: () => {
      queue.length = 0
      round += 1
      busy = false
      quiet()
    },
    close: () => {
      closed = true
      // A reply stopped (the person talked over it) has ended already: its turn's end must not
      // reach whatever listens now.
      if (!stopped && !busy && queue.length === 0) onEnd()
    },
    stop: () => {
      stopped = true
      queue.length = 0
      busy = false
      quiet()
    },
  }
}

/** Speaks the whole of `text`, sentence by sentence. */
export function speak(
  text: string,
  onWord: (at: number) => void,
  onEnd: () => void,
  cloud?: Cloud,
): Speaking | null {
  if (!text.trim()) return null
  const voice = openVoice(onWord, onEnd, undefined, cloud)
  for (const sentence of sentencesFrom(text, 0, true)) voice.add(sentence)
  voice.close()
  return voice
}
