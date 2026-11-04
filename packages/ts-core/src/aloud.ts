/** A sentence of a reply, kept with its offset in the whole text so captions can follow. */
export type Sentence = { text: string; at: number }

// A sentence ends at . ! ? । or ॥ followed by a space, or at a line break. "8.30" and a
// list's "1." are not ends: the first has no space after the mark, the second is too short
// to be a sentence and joins the next.
const END = /[.!?।॥]+(?=\s)|\n/g
const SHORTEST = 4

/** The complete sentences of `text` from offset `from` on. The unfinished rest waits for more
 * text, unless `final`, when it is a sentence too. */
export function sentencesFrom(text: string, from = 0, final = false): Sentence[] {
  const out: Sentence[] = []
  let start = from
  END.lastIndex = from
  for (let m = END.exec(text); m; m = END.exec(text)) {
    let end = m.index + m[0].length
    while (end < text.length && /\s/.test(text.charAt(end))) end += 1
    const piece = text.slice(start, end)
    if (piece.trim().length < SHORTEST) continue
    out.push({ text: piece, at: start })
    start = end
  }
  if (final && text.slice(start).trim()) out.push({ text: text.slice(start), at: start })
  return out
}

export type ReadAlong = {
  /** The reply as far as it has been written ('' when it is withdrawn). */
  show: (written: string) => void
  /** The finished reply: says what of it was not said yet. */
  end: (reply: string) => void
}

/** Speaks a streamed reply sentence by sentence while the rest is still being written
 * (report 36, step 1): `say` gets each complete sentence once, and `hush` stops the voice
 * when the reply is withdrawn or comes back different from what was said. */
export function readAlong(say: (sentence: Sentence) => void, hush: () => void): ReadAlong {
  // What was said, as the text it came from, without the space after its last sentence.
  let said = ''
  const take = (text: string, final: boolean) => {
    if (said && !text.startsWith(said)) {
      // The same reply sent again from its start is still coming; otherwise it was withdrawn
      // or rewritten, and what was said no longer stands.
      if (text && !final && said.startsWith(text)) return
      hush()
      said = ''
    }
    for (const sentence of sentencesFrom(text, said.length, final)) {
      said = text.slice(0, sentence.at + sentence.text.length).trimEnd()
      say(sentence)
    }
  }
  return {
    show: (written) => take(written, false),
    end: (reply) => take(reply, true),
  }
}

/** What a person heard of `aloud` when its voice stopped on the word starting at `at`: the
 * text up to the end of that word, or '' when no word was said. Null when they heard it all,
 * so there is nothing to tell (the reply's spoken length is kept for a reply cut short). */
export function heardUpTo(aloud: string, at: number): string | null {
  if (at < 0) return ''
  const rest = aloud.slice(at).search(/\s/)
  const heard = (rest < 0 ? aloud : aloud.slice(0, at + rest)).trim()
  return heard.length >= aloud.trim().length ? null : heard
}
