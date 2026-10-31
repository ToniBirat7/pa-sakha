import { type Sentence, sentencesFrom, voiceLangForText } from '@pa-sakha/ts-core'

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

/** A queue of sentences said through a voice on this device, each in a voice for its own
 * script; a sentence with none is skipped and `onSkip` called. `onWord` gets the character
 * offset in the whole reply of the word being said (from `boundary` events, or each
 * sentence's start where the voice sends none). Null when the browser cannot speak. */
export function openVoice(
  onWord: (at: number) => void,
  onEnd: () => void,
  onSkip: () => void = () => {},
): Voice | null {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) return null
  const synth = window.speechSynthesis
  const queue: Sentence[] = []
  let busy = false
  let closed = false
  let stopped = false
  const next = () => {
    if (stopped) return
    const part = queue.shift()
    if (!part) {
      busy = false
      if (closed) onEnd()
      return
    }
    const voice = deviceVoice(synth.getVoices(), voiceLangForText(part.text))
    if (!voice) {
      onSkip()
      next()
      return
    }
    busy = true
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
  return {
    add: (sentence) => {
      if (!sentence.text.trim()) return
      queue.push(sentence)
      if (!busy) next()
    },
    hush: () => {
      queue.length = 0
      synth.cancel()
    },
    close: () => {
      closed = true
      if (!busy) next()
    },
    stop: () => {
      stopped = true
      synth.cancel()
    },
  }
}

/** Speaks the whole of `text`, sentence by sentence. Null when no device voice can speak its
 * script, or the browser cannot speak at all. */
export function speak(
  text: string,
  onWord: (at: number) => void,
  onEnd: () => void,
): Speaking | null {
  if (typeof window === 'undefined' || !('speechSynthesis' in window) || !text.trim()) return null
  if (!deviceVoice(window.speechSynthesis.getVoices(), voiceLangForText(text))) return null
  const voice = openVoice(onWord, onEnd)
  if (!voice) return null
  for (const sentence of sentencesFrom(text, 0, true)) voice.add(sentence)
  voice.close()
  return voice
}

/** Asks Chrome for its voice list early; it fills it on first ask. */
export function warmVoices(): void {
  if (typeof window !== 'undefined' && 'speechSynthesis' in window)
    window.speechSynthesis.getVoices()
}
