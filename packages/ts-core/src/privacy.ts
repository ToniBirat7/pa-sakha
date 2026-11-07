/** Who reads a person's words, said where they start and in Settings (A-92's condition: the
 * app says what Google's free tier may do before anyone but the founder uses Sakha). Keep it
 * in step with docs/legal/privacy-policy.md and the registry: speech and the `extract` tier
 * on Gemini's free keys, as are chat, the morning plan and small decisions (A-97), with
 * Groq after them, and `safety.is_personal` text only on endpoints that keep nothing. */
export const READERS_TITLE = 'Who reads what you tell Sakha'

/** The notice's version: a person accepts it with the 18+ confirmation, and the API asks
 * again when it rises (pa_sakha_core.db.accounts.NOTICE_VERSION, held equal by a test). Raise
 * it with any change to READERS or to who reads. */
export const NOTICE_VERSION = 1

export const READERS = [
  "Google's Gemini, on its free service, hears what you say aloud, speaks Sakha's replies, writes Sakha's answers and plans, and reads your messages and notes to sort them into memory. Google may use what it gets to improve its products, and people at Google may read it.",
  'When Sakha spots words about the most personal things, such as a diagnosis, a breakup, pregnancy or abuse, in something you type, only services that keep nothing read it. A voice clip reaches Gemini before Sakha knows what was said.',
  'When Gemini cannot answer, Groq answers instead, which neither trains on what you send nor keeps it.',
] as const
