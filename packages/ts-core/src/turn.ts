// Whether the words heard at the first pause sound like the end of what the person meant to
// say, so the recording can end without waiting out the whole silence. OpenAI's semantic VAD
// does the same with a model ("uhhm" waits longer); this is the cheap form, on the device:
// a sentence that ends, not on a word that leads somewhere.

/** Quiet this long after words that sound finished ends the recording, in place of the full
 * silence wait. */
export const SETTLED_MS = 600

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

/** True when `text` ends a sentence (".", "?", "!" or "।") on a word that does not lead on. */
export function soundsFinished(text: string): boolean {
  const trimmed = text.trim()
  if (!/[.?!।]$/u.test(trimmed) || /\.\.\.$|…$/u.test(trimmed)) return false
  const last = trimmed
    .replace(/[.?!।]+$/u, '')
    .split(/\s+/u)
    .pop()
    ?.replace(/[^\p{L}\p{M}\p{N}]/gu, '')
    .toLowerCase()
  return Boolean(last) && !LEADS_ON.has(last ?? '')
}
