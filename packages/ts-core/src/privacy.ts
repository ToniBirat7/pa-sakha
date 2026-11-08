/** Who reads a person's words, said where they start and in Settings (A-92's condition: the
 * app says what Google's free tier may do before anyone but the founder uses Sakha). Keep it
 * in step with docs/legal/privacy-policy.md and the registry: speech, Talk, search and the
 * `extract` tier on Gemini's free keys, as are chat with its history, the morning plan and
 * small decisions (A-97), with Groq after them and for pictures, `safety.is_personal` text
 * on endpoints that keep nothing first and then Gemini's free keys (A-108), and the founder's
 * reads (ADR 0039). */
export const READERS_TITLE = 'Who reads what you tell Sakha'

/** The notice's version: a person accepts it with the 18+ confirmation, and the API asks
 * again when it rises (pa_sakha_core.db.accounts.NOTICE_VERSION, held equal by a test). Raise
 * it with any change to READERS or to who reads. */
export const NOTICE_VERSION = 3

export const READERS = [
  "During this closed beta Sakha runs on its founder's own computer in Nepal. What you tell it is locked with a key of your own, and backups are deleted after 30 days.",
  "Google's Gemini, on its free service, hears what you say aloud and in Talk, speaks Sakha's replies, searches the web when you ask, writes Sakha's answers and plans, and reads your messages and notes to sort them into memory. Your recent conversation goes along with each new message. Google may use what it gets to improve its products, and people at Google may read it.",
  'When Sakha spots words about the most personal things, such as a diagnosis, a breakup, pregnancy or abuse, in something you type, Groq answers that message first, and Groq keeps nothing. When Groq is busy, Gemini answers it instead. Later messages carry it to Gemini as part of the conversation, and a voice clip reaches Gemini before Sakha knows what was said.',
  'Groq also answers when Gemini cannot, and reads the pictures you add. It neither trains on what you send nor keeps it.',
  'The founder reads the notes you send with Tell the team. A reply you report, or turns you choose to share for debugging, are opened only by a recorded read you can see in Settings.',
] as const

/** The terms and policies the API serves as pages (ADR 0039), linked from the notice. */
export const LEGAL_PAGES = [
  { name: 'privacy', label: 'Privacy policy' },
  { name: 'terms', label: 'Terms of use' },
] as const

export type LegalPage = (typeof LEGAL_PAGES)[number]['name']

export const legalPath = (name: LegalPage) => `/v1/legal/${name}`
