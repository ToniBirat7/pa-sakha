import { type Sentence, sentencesFrom, voiceLangForText } from '@pa-sakha/ts-core'
import type { Voice as SpeechVoice } from 'expo-speech'

let Speech: typeof import('expo-speech') | null = null
try {
  Speech = require('expo-speech')
} catch {
  Speech = null
}

let cachedVoices: SpeechVoice[] | null = null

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

/** A queue of sentences said through a voice on this device (report 36, step 1), each in a
 * voice for its own script; a sentence with none is skipped and `onSkip` called. `onWord`
 * gets the character offset in the whole reply of the word being said (from boundary events,
 * or each sentence's start where the voice sends none). */
export function openVoice(
  onWord: (at: number) => void,
  onEnd: () => void,
  onSkip: () => void = () => {},
): Voice {
  const queue: Sentence[] = []
  let busy = false
  let closed = false
  let stopped = false

  const next = async () => {
    if (stopped) return
    const part = queue.shift()
    if (!part) {
      busy = false
      if (closed && !stopped) onEnd()
      return
    }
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
      void next()
      return
    }
    busy = true
    try {
      Speech.speak(part.text, {
        voice: voice.identifier,
        language: voice.language,
        onStart: () => {
          if (!stopped) onWord(part.at)
        },
        onBoundary: (event: unknown) => {
          if (stopped) return
          const boundary = event as { charIndex?: number } | null
          if (typeof boundary?.charIndex === 'number') {
            onWord(part.at + boundary.charIndex)
          }
        },
        onDone: () => {
          busy = false
          void next()
        },
        onStopped: () => {
          busy = false
        },
        onError: () => {
          busy = false
          void next()
        },
      })
    } catch {
      busy = false
      if (closed && queue.length === 0) onEnd()
    }
  }

  return {
    add: (sentence: Sentence) => {
      if (stopped || !sentence.text.trim()) return
      queue.push(sentence)
      if (!busy) {
        busy = true
        void next()
      }
    },
    hush: () => {
      queue.length = 0
      busy = false
      try {
        if (Speech) void Speech.stop()
      } catch {}
    },
    close: () => {
      closed = true
      if (!busy && queue.length === 0) onEnd()
    },
    stop: () => {
      stopped = true
      queue.length = 0
      busy = false
      try {
        if (Speech) void Speech.stop()
      } catch {}
    },
  }
}

/** Speaks the whole of `text`, sentence by sentence. */
export function speak(
  text: string,
  onWord: (at: number) => void,
  onEnd: () => void,
): Speaking | null {
  if (!text.trim()) return null
  const voice = openVoice(onWord, onEnd)
  for (const sentence of sentencesFrom(text, 0, true)) voice.add(sentence)
  voice.close()
  return voice
}
