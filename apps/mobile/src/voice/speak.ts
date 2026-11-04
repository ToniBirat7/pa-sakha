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
// for this long, so a voice or a player that cannot stream costs one wait and not one a sentence;
// the server rests a voice of its own for about as long (`speaking.VOICE_REST_S`), and the two
// stacked at two minutes each kept the first words late long after the voice was back (report
// 48 D8).
export const STREAMS_REST_MS = 20_000
let streamsRestUntil = 0
// The most one request to the server's voice carries (`speaking.MAX_CHARS`): a reply's later
// sentences are asked for together in pieces this long, so a reply costs two requests, not one
// a sentence, against a voice that takes a few a minute (report 48 D9).
export const CHUNK_CHARS = 600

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
 * reply of the word being said (from boundary events, or audio progress share where none exist).
 * The first sentence is asked for at once (streamed when the person waits on it); the ones
 * after it are held and asked for together, in pieces of at most `CHUNK_CHARS` in one script,
 * when the reply is complete or the first sentence has been said. */
export function openVoice(
  onWord: (at: number) => void,
  onEnd: () => void,
  onSkip: () => void = () => {},
  cloud?: Cloud,
): Voice {
  // `starts`: where each word of `text` begins in the whole reply, for a piece made of several
  // sentences, whose own text runs them together with one space.
  type Part = Sentence & { audio: Promise<CloudSaid> | null; again?: boolean; starts?: number[] }
  const queue: Part[] = []
  // Sentences after the first, not yet asked for.
  const held: Sentence[] = []
  let askedAny = false
  let asking = cloud ? new AbortController() : null
  let activePlayer: { pause?: () => void; release?: () => void; remove?: () => void } | null = null
  let activeTempFile: { delete?: () => void } | null = null
  let activeSub: { remove?: () => void } | null = null
  let busy = false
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
            if (!part.starts) return onWord(part.at + boundary.charIndex)
            const rel = wordStarts(part.text)
            let word = 0
            while (word + 1 < rel.length && (rel[word + 1] ?? 0) <= boundary.charIndex) word += 1
            onWord(part.starts[word] ?? part.at)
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
  // comes after about 1.1 s (report 43 section 11), the server gives up on starting one after
  // 3 s (`speaking.STREAM_FIRST_S`), and a slow link needs a little past that.
  const STREAM_OPENS_MS = 6000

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
      activePlayer = player
      activeTempFile = tempFile
      const rel = wordStarts(part.text)
      const starts = part.starts ?? rel.map((o) => part.at + o)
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
      // more, whole, so the reply stays in one voice.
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
          playing?: boolean
          didJustFinish?: boolean
          error?: string | null
        } | null
        if (st?.error) {
          if (opening) clearTimeout(opening)
          failed()
          return
        }
        // Playing, or sound already out: the stream is open, however long its first piece
        // takes to buffer (report 48 D10).
        if (st?.playing || (st?.currentTime ?? 0) > 0) begun = true
        // A stream's WAV gives no length (its player reads it as a day): estimated from the text.
        const length =
          st?.duration && st.duration > 0 && st.duration < LONGEST_SENTENCE_S
            ? st.duration
            : part.text.length / CHARS_A_SECOND
        if (typeof st?.currentTime === 'number' && length > 0) {
          const share = st.currentTime / length
          while (said + 1 < rel.length && (rel[said + 1] ?? 0) <= share * part.text.length) {
            said += 1
            onWord(starts[said] ?? part.at)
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

  // The held sentences, asked for together in pieces of one script and at most `CHUNK_CHARS`.
  const ask = () => {
    if (!held.length) return
    const pieces: Sentence[][] = []
    for (const sentence of held.splice(0)) {
      const last = pieces[pieces.length - 1]
      const first = last?.[0]
      if (
        last &&
        first &&
        voiceLangForText(first.text) === voiceLangForText(sentence.text) &&
        last.reduce((n, s) => n + s.text.length + 1, 0) + sentence.text.length <= CHUNK_CHARS
      ) {
        last.push(sentence)
      } else {
        pieces.push([sentence])
      }
    }
    for (const piece of pieces) {
      const text = piece.map((s) => s.text).join(' ')
      const starts = piece.flatMap((s) => wordStarts(s.text).map((o) => s.at + o))
      const at = piece[0]?.at ?? 0
      const audio = cloud && asking ? cloud(text, asking.signal, false) : null
      queue.push({ text, at, starts, audio })
    }
  }

  function next() {
    if (stopped) return
    if (!queue.length && held.length) ask()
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
        // The server tried every voice it has: the device says it now, rather than after a
        // second wait on the same voices (report 48 D7).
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
      if (askedAny && cloud) {
        held.push(sentence)
        if (held.reduce((n, s) => n + s.text.length + 1, 0) >= CHUNK_CHARS) ask()
        if (!busy) next()
        return
      }
      askedAny = true
      const waiting = !busy && queue.length === 0 && Date.now() >= streamsRestUntil
      const audio = cloud && asking ? cloud(sentence.text, asking.signal, waiting) : null
      queue.push({ ...sentence, audio })
      if (!busy) next()
    },
    hush: () => {
      queue.length = 0
      held.length = 0
      round += 1
      busy = false
      quiet()
    },
    close: () => {
      closed = true
      // The reply is complete: what is held is asked for now, while the first sentence is said.
      ask()
      // A reply stopped (the person talked over it) has ended already: its turn's end must not
      // reach whatever listens now.
      if (!stopped && !busy && queue.length === 0) onEnd()
      else if (!busy) next()
    },
    stop: () => {
      stopped = true
      queue.length = 0
      held.length = 0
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
