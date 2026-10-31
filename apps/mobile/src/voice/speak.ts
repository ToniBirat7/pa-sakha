import { voiceLangForText } from '@pa-sakha/ts-core'
import * as Speech from 'expo-speech'

/** Filters voices from Speech.getAvailableVoicesAsync() to only include on-device voices.
 * Google TTS names local voices with "...-local", whereas "...-network" voices send the text
 * to Google servers. Returns null if no local voice matches the target language. */
export function pickDeviceVoice(
  voices: readonly Speech.Voice[],
  lang: 'ne-NP' | 'en-US',
): Speech.Voice | null {
  const isDeviceVoice = (v: Speech.Voice) => {
    const id = v.identifier.toLowerCase()
    if (id.includes('network')) return false
    return id.includes('local') || !id.includes('-network')
  }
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

/** Sentences, each kept with its offset in the whole text so captions can follow. */
export function sentences(text: string): { text: string; at: number }[] {
  const out: { text: string; at: number }[] = []
  const pattern = /[^.!?।\n]+[.!?।]*\s*/g
  for (const m of text.matchAll(pattern)) {
    if (m[0].trim()) out.push({ text: m[0], at: m.index ?? 0 })
  }
  return out
}

export type Speaking = {
  /** Stops at once; `onEnd` is not called. */
  stop: () => void
}

/** Speaks `text` sentence by sentence through a voice on this device. `onWord` gets the
 * character span `[from, to)` in `text` of the word being said (from `onBoundary` events), or
 * the whole sentence when the voice sends no word boundaries. Returns null when no device voice
 * can speak it. */
export async function speak(
  text: string,
  onWord: (from: number, to: number) => void,
  onEnd: () => void,
): Promise<Speaking | null> {
  if (!text.trim()) return null
  const voices = await Speech.getAvailableVoicesAsync().catch(() => [] as Speech.Voice[])
  const voice = pickDeviceVoice(voices, voiceLangForText(text))
  if (!voice) return null
  const parts = sentences(text)
  let stopped = false
  let index = 0

  const next = () => {
    if (stopped) return
    const part = parts[index]
    if (!part) {
      onEnd()
      return
    }
    index += 1
    try {
      Speech.speak(part.text, {
        voice: voice.identifier,
        language: voice.language,
        onStart: () => {
          if (!stopped) onWord(part.at, part.at + part.text.length)
        },
        onBoundary: (event: unknown) => {
          if (stopped) return
          const boundary = event as { charIndex?: number } | null
          if (typeof boundary?.charIndex === 'number') {
            const at = part.at + boundary.charIndex
            onWord(at, at)
          }
        },
        onDone: next,
        onStopped: () => {},
        onError: next,
      })
    } catch {
      onEnd()
    }
  }

  try {
    void Speech.stop()
  } catch {
    // Ignore stop errors before speaking.
  }
  next()

  return {
    stop: () => {
      stopped = true
      try {
        void Speech.stop()
      } catch {
        // Ignore stop errors in unsupported environments.
      }
    },
  }
}
