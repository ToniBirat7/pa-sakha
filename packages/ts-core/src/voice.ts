import type { ApiClient, Schemas } from './api'
import type { DeviceFile } from './documents'

const FIRST: readonly string[] = [
  '1',
  '१',
  'one',
  'first',
  'the first',
  'the first one',
  'option 1',
  'option १',
  'option one',
  'option first',
  'number 1',
  'number १',
  'number one',
  'choice 1',
  'choice one',
  'pahilo',
  'pahila',
  'pehla',
  'pehle',
  'pahilo wota',
  'pahilo chij',
  'ek',
  'ek number',
  'number ek',
  'vikalp 1',
  'vikalp ek',
  'पहिलो',
  'पहिला',
  'पहला',
  'एक',
  'नम्बर १',
  'नम्बर 1',
  'नम्बर एक',
  'एक नम्बर',
  'विकल्प १',
  'विकल्प एक',
  'पहिलो वल़ा',
  'पहिलो वटा',
  'पहिलो छान्नुहोस्',
]

const SECOND: readonly string[] = [
  '2',
  '२',
  'two',
  'second',
  'the second',
  'the second one',
  'option 2',
  'option २',
  'option two',
  'option second',
  'number 2',
  'number २',
  'number two',
  'choice 2',
  'choice two',
  'dosro',
  'dusra',
  'doosra',
  'dosro wota',
  'dui',
  'do',
  'dui number',
  'do number',
  'number dui',
  'number do',
  'vikalp 2',
  'vikalp dui',
  'दोस्रो',
  'दुसरा',
  'दूसरा',
  'दुई',
  'दो',
  'नम्बर २',
  'नम्बर 2',
  'नम्बर दुई',
  'नम्बर दो',
  'दुई नम्बर',
  'विकल्प २',
  'विकल्प दुई',
  'दोस्रो वटा',
]

const THIRD: readonly string[] = [
  '3',
  '३',
  'three',
  'third',
  'the third',
  'the third one',
  'option 3',
  'option ३',
  'option three',
  'option third',
  'number 3',
  'number ३',
  'number three',
  'choice 3',
  'choice three',
  'tesro',
  'tisra',
  'teesra',
  'tesro wota',
  'tin',
  'teen',
  'tin number',
  'teen number',
  'number tin',
  'number teen',
  'vikalp 3',
  'vikalp tin',
  'तेस्रो',
  'तीसरा',
  'तिसरा',
  'तीन',
  'नम्बर ३',
  'नम्बर 3',
  'नम्बर तीन',
  'तीन नम्बर',
  'विकल्प ३',
  'विकल्प तीन',
  'तेस्रो वटा',
]

const FOURTH: readonly string[] = [
  '4',
  '४',
  'four',
  'fourth',
  'the fourth',
  'the fourth one',
  'option 4',
  'option ४',
  'option four',
  'option fourth',
  'number 4',
  'number ४',
  'number four',
  'choice 4',
  'choice four',
  'chautho',
  'chautha',
  'chautho wota',
  'char',
  'chaar',
  'char number',
  'chaar number',
  'number char',
  'vikalp 4',
  'चौथो',
  'चौथा',
  'चार',
  'नम्बर ४',
  'नम्बर 4',
  'नम्बर चार',
  'चार नम्बर',
  'विकल्प ४',
  'विकल्प चार',
]

const FIFTH: readonly string[] = [
  '5',
  '५',
  'five',
  'fifth',
  'the fifth',
  'the fifth one',
  'option 5',
  'option ५',
  'option five',
  'option fifth',
  'number 5',
  'number ५',
  'number five',
  'choice 5',
  'choice five',
  'pachau',
  'panchau',
  'paanchau',
  'pach',
  'paanch',
  'panch',
  'pach number',
  'paanch number',
  'पाँचौं',
  'पाँचौ',
  'पाचौ',
  'पाँच',
  'पांच',
  'नम्बर ५',
  'नम्बर 5',
  'नम्बर पाँच',
  'विकल्प ५',
]

const POSITIONS: readonly (readonly string[])[] = [FIRST, SECOND, THIRD, FOURTH, FIFTH]

const LAST: readonly string[] = [
  'last',
  'the last',
  'the last one',
  'last one',
  'last option',
  'antim',
  'antim wota',
  'last ko',
  'aakhiri',
  'akhiri',
  'अन्तिम',
  'अन्तिम वटा',
  'आखिरी',
]

const YES: readonly string[] = [
  'yes',
  'yeah',
  'yep',
  'approve',
  'confirm',
  'ok',
  'okay',
  'sure',
  'do it',
  'go ahead',
  'hunchha',
  'huncha',
  'hunxa',
  'ho',
  'thik chha',
  'thik cha',
  'theek hai',
  'thik hai',
  'haan',
  'ha',
  'gar',
  'gara',
  'garnus',
  'हुन्छ',
  'हो',
  'ठीक छ',
  'ठिक छ',
  'ठीक है',
  'ठिक है',
  'हाँ',
  'गर',
  'गर्नुस्',
  'गर्नुहोस्',
  'स्वीकृत',
]

/** Normalizes spoken or typed choice text so punctuation, quotes, and case do not get in the way. */
function cleanChoice(text: string): string {
  return text
    .toLowerCase()
    .replace(/^[.,?!।:;"'()[\]{}\s-]+|[.,?!।:;"'()[\]{}\s-]+$/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

const STOP_WORDS = new Set([
  'the',
  'a',
  'an',
  'on',
  'at',
  'in',
  'to',
  'for',
  'with',
  'of',
  'please',
  'pick',
  'choose',
  'select',
  'option',
  'number',
  'choice',
])

/** Whether `phrase` occurs in `text` as whole words. */
function hasPhrase(text: string, phrase: string): boolean {
  const words = (t: string) =>
    ` ${t
      .replace(/[.,?!।:;"'()]/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()} `
  return words(text).includes(words(phrase))
}

/** Maps what a person said ("the first one", "pahilo", "पहिलो", "2", "number two", or an
 * option's own words) to one of `options`, or `null` when nothing or more than one matches. */
export function parseSpokenChoice(text: string, options: readonly string[]): string | null {
  if (options.length === 0) return null
  const said = cleanChoice(text)
  if (!said) return null

  const normalizedOptions = options.map((opt) => ({ raw: opt, clean: cleanChoice(opt) }))

  // 1. Exact match with an option's own text takes priority.
  for (const opt of normalizedOptions) {
    if (opt.clean && opt.clean === said) return opt.raw
  }

  // 2. Ordinal or cardinal position in English, romanized Nepali/Hindi, or Devanagari.
  for (let i = 0; i < POSITIONS.length && i < options.length; i += 1) {
    if (POSITIONS[i]?.includes(said)) return options[i] ?? null
  }
  if (LAST.includes(said)) {
    return options[options.length - 1] ?? null
  }

  // Also strip polite wrappers like "please choose the first one" or "pahilo chij gara".
  const stripped = said
    .replace(/^(?:please\s+)?(?:pick|choose|select|go with|take|i want|malai)\s+/i, '')
    .replace(/\s+(?:please|thanks|thank you|hai|ni|gara|garnus|chhan|छान्नुहोस्|गर|गर्नुस्)$/i, '')
    .trim()
  if (stripped && stripped !== said) {
    for (let i = 0; i < POSITIONS.length && i < options.length; i += 1) {
      if (POSITIONS[i]?.includes(stripped)) return options[i] ?? null
    }
    if (LAST.includes(stripped)) {
      return options[options.length - 1] ?? null
    }
  }

  // 3. Unique substring containment (either the spoken phrase contains one option's label,
  // or one option's label contains the spoken phrase of at least 3 characters).
  // Whole words only: the option "No" is not inside "not now".
  const substringMatches = normalizedOptions.filter((opt) => {
    if (!opt.clean) return false
    if (hasPhrase(said, opt.clean)) return true
    if (stripped.length >= 3 && hasPhrase(opt.clean, stripped)) return true
    return false
  })
  if (substringMatches.length === 1) {
    return substringMatches[0]?.raw ?? null
  }

  // 4. Unique significant word overlap (words of >= 3 chars not in STOP_WORDS).
  const words = stripped
    .split(' ')
    .map((w) => cleanChoice(w))
    .filter((w) => w.length >= 3 && !STOP_WORDS.has(w))
  if (words.length > 0) {
    const wordMatches = normalizedOptions.filter((opt) => {
      const optWords = opt.clean.split(' ').map((w) => cleanChoice(w))
      return words.every((w) => optWords.includes(w))
    })
    if (wordMatches.length === 1) {
      return wordMatches[0]?.raw ?? null
    }
  }

  return null
}

/** Whether a spoken phrase is an affirmative "yes / approve / हुन्छ / ठीक छ" for focusing the
 * Approve button on an approval card (ADR 0010, ADR 0035: never executes without a tap). */
export function isSpokenApprovalYes(text: string): boolean {
  const said = cleanChoice(text)
  if (!said) return false
  if (YES.includes(said) || FIRST.includes(said)) return true
  const stripped = said
    .replace(/^(?:please\s+)?/, '')
    .replace(/\s+(?:please|it|that|now|hai|ni)$/, '')
    .trim()
  return YES.includes(stripped) || FIRST.includes(stripped)
}

/** Which BCP-47 language tag to prefer when speaking `text` aloud: Devanagari script needs
 * a Nepali (`ne-NP`) or Hindi (`hi-IN`) voice; Latin script uses English (`en-IN` / `en-US`). */
export function voiceLangForText(text: string): 'ne-NP' | 'en-US' {
  return /[\u0900-\u097F]/.test(text) ? 'ne-NP' : 'en-US'
}

/** Formats the spoken readout for a turn's reply, plus any question card or approval card
 * with its choices numbered so the person can answer by voice, tap, or typing. */
export function spokenTurnText(
  reply: string,
  questions: readonly { question: string; options: readonly string[] }[] = [],
  approvals: readonly { tool: string; reason: string }[] = [],
): string {
  const parts: string[] = []
  if (reply.trim()) parts.push(reply.trim())
  const q = questions[0]
  if (q) {
    const numbered = q.options.map((opt, idx) => `Option ${idx + 1}: ${opt}.`).join(' ')
    parts.push(`${q.question} ${numbered}`.trim())
  }
  const a = approvals[0]
  if (a) {
    const toolLabel = a.tool.replaceAll('_', ' ')
    parts.push(
      `Approval needed for ${toolLabel}: ${a.reason}. Tap Approve to confirm, or Reject to cancel.`,
    )
  }
  return parts.join(' ')
}

/** The multipart body of a recorded clip, for `POST /v1/voice` and `POST /v1/voice/words`. */
function voiceForm(audio: Blob | DeviceFile, fields: Record<string, string>): FormData {
  const form = new FormData()
  if ('uri' in audio) {
    form.append('audio', audio as unknown as Blob)
  } else {
    const type = (audio.type || 'audio/webm').split(';', 1)[0]?.trim() || 'audio/webm'
    const ext = type.includes('mp4')
      ? 'm4a'
      : type.includes('ogg')
        ? 'ogg'
        : type.includes('wav')
          ? 'wav'
          : type.includes('mpeg') || type.includes('mp3')
            ? 'mp3'
            : 'webm'
    form.append(
      'audio',
      audio.type === type ? audio : audio.slice(0, audio.size, type),
      `voice.${ext}`,
    )
  }
  for (const [name, value] of Object.entries(fields)) form.append(name, value)
  return form
}

/** Sends one recorded audio clip to `POST /v1/voice`: its words take a chat turn. */
export async function sendVoice(
  api: ApiClient,
  audio: Blob | DeviceFile,
  timezone: string,
  id?: string,
): Promise<{ data?: Schemas['VoiceOut']; error?: unknown; response: Response }> {
  const fields = { timezone, ...(id ? { id } : {}) }
  return api.POST('/v1/voice', {
    body: { audio: '', ...fields },
    bodySerializer: () => voiceForm(audio, fields),
  })
}

/** Sends one clip to `POST /v1/voice/words`: only its words come back and no turn starts, so a
 * spoken choice can answer an open card without also reaching the model as a chat message. */
export async function hearWords(
  api: ApiClient,
  audio: Blob | DeviceFile,
  questionId?: string,
): Promise<{ data?: Schemas['WordsOut']; error?: unknown; response: Response }> {
  return api.POST('/v1/voice/words', {
    body: { audio: '' },
    bodySerializer: () => voiceForm(audio, questionId ? { question_id: questionId } : {}),
  })
}

/** What `POST /v1/voice/speech` gave for one sentence: its audio, or none, and whether the
 * server has no cloud voice at all (or none left today), so later sentences need not ask; or,
 * from `cloudStream`, the address a player opens to hear it as it is made. */
export type CloudSaid = {
  audio: Blob | null
  off: boolean
  url?: string
  /** What a player sends to open `url` (the phone's sign-in; a browser sends its cookie). */
  headers?: Record<string, string>
}

/** One sentence said by `POST /v1/voice/speech`, the server's voice (report 36,
 * step 3). Without audio the device voice says the sentence instead. */
export async function cloudSpeech(
  api: ApiClient,
  text: string,
  signal?: AbortSignal,
): Promise<CloudSaid> {
  try {
    const { data, error, response } = await api.POST('/v1/voice/speech', {
      body: { text },
      parseAs: 'blob',
      signal: signal ?? null,
    })
    if (response.ok && data instanceof Blob && data.size > 0) return { audio: data, off: false }
    const refusal: unknown = error
    const detail =
      refusal && typeof refusal === 'object' && 'detail' in refusal ? String(refusal.detail) : ''
    return {
      audio: null,
      off: response.status === 429 || (response.status === 503 && detail === 'no voice is set up'),
    }
  } catch {
    return { audio: null, off: false }
  }
}

/** One sentence handed to `POST /v1/voice/speech/stream`, to be heard as the server's voice
 * makes it (report 43, step 4: the first sound about two seconds sooner); `url` is opened by a
 * player once, within five minutes, with the person's sign-in. A player that cannot open it asks
 * `cloudSpeech` for the sentence whole. */
export async function cloudStream(
  api: ApiClient,
  text: string,
  signal?: AbortSignal,
): Promise<CloudSaid> {
  try {
    const { data, response } = await api.POST('/v1/voice/speech/stream', {
      body: { text },
      signal: signal ?? null,
    })
    if (response.ok && data?.url) return { audio: null, off: false, url: data.url }
    return { audio: null, off: response.status === 429 }
  } catch {
    return { audio: null, off: false }
  }
}

/** A stage of one spoken turn, in milliseconds from the end of speech (report 43, step 1). */
export type VoiceStage = 'heard_ms' | 'written_ms' | 'sounded_ms' | 'total_ms'
// The longest stage the API keeps; a longer one is left out rather than sent and refused.
const LONGEST_STAGE_MS = 120_000

/** How long one spoken turn took on this device: started at the end of speech, each stage
 * marked once when it first happens, and sent once with no words in it. `send` does nothing
 * before the words came back, and a failed send is let go: a timing is never worth a retry. */
export type VoiceClock = {
  mark: (stage: VoiceStage) => void
  /** The turn went over the live socket, not the clip routes (report 43, step 2). */
  over: (transport: 'clip' | 'socket') => void
  send: (api: ApiClient) => void
}

export function voiceClock(
  platform: 'android' | 'web',
  now: () => number = () => performance.now(),
): VoiceClock {
  const start = now()
  const found: Partial<Record<VoiceStage, number>> = {}
  let transport: 'clip' | 'socket' = 'clip'
  let sent = false
  return {
    mark: (stage) => {
      const ms = Math.round(now() - start)
      if (found[stage] === undefined && ms <= LONGEST_STAGE_MS) found[stage] = ms
    },
    over: (way) => {
      transport = way
    },
    send: (api) => {
      if (sent || found.heard_ms === undefined) return
      sent = true
      api.POST('/v1/voice/timings', { body: { platform, transport, ...found } }).catch(() => {})
    },
  }
}
