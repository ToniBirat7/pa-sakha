import { type CloudSaid, type Sentence, sentencesFrom, voiceLangForText } from '@pa-sakha/ts-core'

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

/** Asks the server's voice for one sentence (`cloudSpeech`); null audio means the device says
 * it, and `off` that later sentences need not ask. */
/** `waiting`: nothing is said or queued before this sentence, so the person waits on its
 * first sound and it may be streamed; later ones are asked for whole, ahead of their turn. */
export type Cloud = (text: string, signal: AbortSignal, waiting?: boolean) => Promise<CloudSaid>

// After a stream that did not play, sentences are asked for whole for this long, as the server
// rests a voice that said nothing, so a voice that cannot stream costs one wait and not one a
// sentence.
const STREAMS_REST_MS = 120_000
let streamsRestUntil = 0

/** The words of `text`, each with where it starts. */
function wordStarts(text: string): number[] {
  return [...text.matchAll(/\S+/g)].map((m) => m.index ?? 0)
}

/** A queue of sentences said in order, each by the server's voice when `cloud` is given and
 * has one, else by a voice on this device for its own script; a sentence neither can say is
 * skipped and `onSkip` called. The server is asked for every sentence as soon as it is queued,
 * so the next is ready when one ends. `onWord` gets the character offset in the whole reply of
 * the word being said (from `boundary` events, from the audio's progress, or each sentence's
 * start where neither exists). Null when the browser cannot speak at all. */
export function openVoice(
  onWord: (at: number) => void,
  onEnd: () => void,
  onSkip: () => void = () => {},
  cloud?: Cloud,
): Voice | null {
  const synth =
    typeof window !== 'undefined' && 'speechSynthesis' in window ? window.speechSynthesis : null
  if (!synth && !cloud) return null
  type Part = Sentence & { audio: Promise<CloudSaid> | null; again?: boolean }
  const queue: Part[] = []
  let asking = cloud ? new AbortController() : null
  let player: HTMLAudioElement | null = null
  let frame = 0
  let busy = false
  // Once a reply is in Sakha's voice it stays in it: a sentence the server did not say is asked
  // for once more before the browser's voice says it, which sounded like a second speaker.
  let spokeCloud = false
  let closed = false
  let stopped = false
  let round = 0 // a hush starts a new round; what an older round was waiting for is dropped

  const quiet = () => {
    asking?.abort()
    if (asking) asking = new AbortController()
    cancelAnimationFrame(frame)
    if (player) {
      player.pause()
      URL.revokeObjectURL(player.src)
      player = null
    }
    synth?.cancel()
  }

  const onDevice = (part: Part) => {
    const voice = synth ? deviceVoice(synth.getVoices(), voiceLangForText(part.text)) : null
    if (!synth || !voice) {
      onSkip()
      next()
      return
    }
    const utterance = new SpeechSynthesisUtterance(part.text)
    utterance.voice = voice
    utterance.lang = voice.lang
    utterance.onstart = () => onWord(part.at)
    utterance.onboundary = (event) => {
      if (event.name === 'word') onWord(part.at + event.charIndex)
    }
    const mine = round
    const after = () => {
      if (mine === round) next()
    }
    utterance.onend = after
    utterance.onerror = after
    synth.speak(utterance)
  }

  // Characters a voice says a second, for a streamed sentence whose length is not known yet.
  const CHARS_A_SECOND = 14

  const play = (part: Part, got: CloudSaid) => {
    const sound = new Audio(got.url ?? URL.createObjectURL(got.audio as Blob))
    spokeCloud = true
    player = sound
    const starts = wordStarts(part.text)
    let said = -1
    // The server's voice sends no word timing: a word is lit when the audio has played the
    // same share of itself as the text before the word is of the sentence.
    const follow = () => {
      if (player !== sound) return
      const length = Number.isFinite(sound.duration)
        ? sound.duration
        : part.text.length / CHARS_A_SECOND
      const share = length > 0 ? sound.currentTime / length : 0
      while (said + 1 < starts.length && (starts[said + 1] ?? 0) <= share * part.text.length) {
        said += 1
        onWord(part.at + (starts[said] ?? 0))
      }
      frame = requestAnimationFrame(follow)
    }
    const done = () => {
      if (player !== sound) return
      cancelAnimationFrame(frame)
      URL.revokeObjectURL(sound.src)
      player = null
      next()
    }
    sound.onended = done
    sound.onerror = () => {
      if (player !== sound) return
      cancelAnimationFrame(frame)
      URL.revokeObjectURL(sound.src)
      player = null
      // A stream that could not be opened is asked for once more, whole, as a sentence the
      // server did not say is, so a reply begun in Sakha's voice stays in it.
      if (got.url) streamsRestUntil = Date.now() + STREAMS_REST_MS
      if (got.url && !part.again && cloud && asking) {
        queue.unshift({ ...part, again: true, audio: cloud(part.text, asking.signal, false) })
        next()
        return
      }
      onDevice(part)
    }
    sound.play().then(
      () => {
        frame = requestAnimationFrame(follow)
      },
      () => sound.onerror?.(new Event('error')),
    )
  }

  function next() {
    if (stopped) return
    const part = queue.shift()
    if (!part) {
      busy = false
      if (closed) onEnd()
      return
    }
    busy = true
    if (!part.audio) {
      onDevice(part)
      return
    }
    const mine = round
    part.audio.then((got) => {
      if (stopped || mine !== round) return
      if (got.audio || got.url) {
        play(part, got)
        return
      }
      if (spokeCloud && !part.again && cloud && asking && !got.off) {
        queue.unshift({ ...part, again: true, audio: cloud(part.text, asking.signal) })
        next()
        return
      }
      if (got.off) cloud = undefined
      onDevice(part)
    })
  }

  quiet()
  return {
    add: (sentence) => {
      if (!sentence.text.trim()) return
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
      if (!busy) next()
    },
    stop: () => {
      stopped = true
      quiet()
    },
  }
}

/** Speaks the whole of `text`, sentence by sentence. Null when there is no server voice and no
 * device voice can speak its script, or the browser cannot speak at all. */
export function speak(
  text: string,
  onWord: (at: number) => void,
  onEnd: () => void,
  cloud?: Cloud,
): Speaking | null {
  if (typeof window === 'undefined' || !text.trim()) return null
  const device = 'speechSynthesis' in window ? window.speechSynthesis.getVoices() : []
  if (!cloud && !deviceVoice(device, voiceLangForText(text))) return null
  const voice = openVoice(onWord, onEnd, undefined, cloud)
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
