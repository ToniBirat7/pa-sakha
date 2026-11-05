// Whether the words heard at the first pause sound like the end of what the person meant to
// say, so the recording can end without waiting out the whole silence. OpenAI's semantic VAD
// does the same with a model ("uhhm" waits longer); this is the cheap form, on the device:
// a question that ends, not on a word that leads somewhere. A statement that ends is not
// enough: the transcriber puts a full stop after nearly every utterance, and a thought-pause
// after one complete sentence sent what the person had only begun (report 48 D3).

/** Quiet this long after words that sound finished ends the recording, in place of the full
 * silence wait: a question is answered a little sooner, and nothing else is cut short. */
export const SETTLED_MS = 900

/** Talking this long is a brain dump, not a request (report 43 section 5.3): from then on a
 * pause is taken as thinking, so the clip ends only on `DUMP_QUIET_MS` of quiet or a tap. */
export const DUMPING_AFTER_MS = 20_000
export const DUMP_QUIET_MS = 3000

/** The quiet that ends the clip, `spokenMs` after the person began to talk: the full silence
 * wait, `SETTLED_MS` after words that sound finished, or a dump's longer wait, which no
 * finished-sounding sentence shortens. */
export function quietToEnd(spokenMs: number, settled: boolean, silenceMs: number): number {
  if (spokenMs >= DUMPING_AFTER_MS) return DUMP_QUIET_MS
  return settled ? SETTLED_MS : silenceMs
}

// Words a sentence does not end on in English, romanised Nepali and Nepali, and fillers.
// Nepali particles that can close a sentence ("ki" in a question, "pani", "chai") are not here.
const LEADS_ON = new Set([
  'a',
  'an',
  'and',
  'because',
  'but',
  'if',
  'like',
  'or',
  'so',
  'than',
  'that',
  'the',
  'then',
  'to',
  'when',
  'with',
  'of',
  'um',
  'umm',
  'uh',
  'uhm',
  'hmm',
  'ani',
  'ra',
  'tara',
  'bhane',
  'bhanera',
  'अनि',
  'र',
  'तर',
  'भने',
  'भनेर',
])

// Nepali words a question ends on when the transcriber writes no question mark.
const ASKS = new Set(['ki', 'ho', 'कि', 'हो'])

/** True when `text` ends a question ("?", or a Nepali question word before the full stop) on a
 * word that does not lead on: the person awaits an answer, so the silence wait is shortened. */
export function soundsFinished(text: string): boolean {
  const trimmed = text.trim()
  if (!/[.?!।]$/u.test(trimmed) || /\.\.\.$|…$/u.test(trimmed)) return false
  const last = trimmed
    .replace(/[.?!।]+$/u, '')
    .split(/\s+/u)
    .pop()
    ?.replace(/[^\p{L}\p{M}\p{N}]/gu, '')
    .toLowerCase()
  if (!last || LEADS_ON.has(last)) return false
  return /\?$/u.test(trimmed) || ASKS.has(last)
}
