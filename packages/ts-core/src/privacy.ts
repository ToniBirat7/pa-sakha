/** Who reads a person's words, said where they start and in Settings (A-92's condition: the
 * app says what Google's free tier may do before anyone but the founder uses Sakha). Keep it
 * in step with docs/legal/privacy-policy.md and the registry: speech and the `extract` tier
 * on Gemini's free keys, `safety.is_personal` text only on endpoints that keep nothing, and
 * chat on endpoints that do not train. */
export const READERS_TITLE = 'Who reads what you tell Sakha'

export const READERS = [
  "Google's Gemini, on its free service, hears what you say aloud, speaks Sakha's replies, and reads your messages and notes to sort them into memory. Google may use what it gets to improve its products, and people at Google may read it.",
  'When Sakha spots words about the most personal things, such as a diagnosis, a breakup, pregnancy or abuse, in something you type, only services that keep nothing read it. A voice clip reaches Gemini before Sakha knows what was said.',
  "Sakha's chat replies come from services that do not train on what you send.",
] as const
