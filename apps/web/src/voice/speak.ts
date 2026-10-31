import { voiceLangForText } from '@pa-sakha/ts-core'

/** A voice on this device for the text's script, or none: a network voice (Chrome's "Google"
 * voices) sends the text to its maker, and a reply can hold anything the person has said. */
export function deviceVoice(
  voices: readonly SpeechSynthesisVoice[],
  lang: 'ne-NP' | 'en-US',
): SpeechSynthesisVoice | null {
  const here = voices.filter((v) => v.localService)
  const wanted = lang === 'ne-NP' ? ['ne', 'hi'] : ['en-in', 'en']
  for (const prefix of wanted) {
    const found = here.find((v) => v.lang.toLowerCase().replace('_', '-').startsWith(prefix))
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
 * character offset in `text` of the word being said (from `boundary` events, or each
 * sentence's start where the voice sends none). Returns null when no device voice can speak
 * it, or the browser cannot speak at all. */
export function speak(
  text: string,
  onWord: (at: number) => void,
  onEnd: () => void,
): Speaking | null {
  if (typeof window === 'undefined' || !('speechSynthesis' in window) || !text.trim()) return null
  const synth = window.speechSynthesis
  const voice = deviceVoice(synth.getVoices(), voiceLangForText(text))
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
    const utterance = new SpeechSynthesisUtterance(part.text)
    utterance.voice = voice
    utterance.lang = voice.lang
    utterance.onstart = () => onWord(part.at)
    utterance.onboundary = (event) => {
      if (event.name === 'word') onWord(part.at + event.charIndex)
    }
    utterance.onend = next
    utterance.onerror = next
    synth.speak(utterance)
  }
  synth.cancel()
  next()
  return {
    stop: () => {
      stopped = true
      synth.cancel()
    },
  }
}

/** Asks Chrome for its voice list early; it fills it on first ask. */
export function warmVoices(): void {
  if (typeof window !== 'undefined' && 'speechSynthesis' in window)
    window.speechSynthesis.getVoices()
}
