import { Lexer, type Token, type Tokens } from 'marked'

// A reply as Sakha's own small tree (report 44): both apps draw this and never markdown, so
// what a reply may load or open is decided here, once. A picture is never fetched (an image
// address can carry the conversation out), HTML is shown as the text it is, and only https,
// http, mailto and tel become links.

export type Inline =
  | { type: 'text'; text: string }
  | { type: 'strong' | 'emphasis' | 'delete'; children: Inline[] }
  | { type: 'code'; text: string }
  | { type: 'break' }
  | { type: 'link'; href: string; host: string; children: Inline[] }

type Common = {
  /** The block's markdown, which a drawn block compares to know it has not changed. */
  source: string
  /** Whether the block holds Devanagari, so a screen reader reads it as such. */
  deva: boolean
}

export type Align = 'left' | 'center' | 'right' | null

export type Block = Common &
  (
    | { type: 'paragraph'; children: Inline[] }
    | { type: 'heading'; level: 1 | 2 | 3; children: Inline[] }
    | { type: 'list'; ordered: boolean; start: number; items: Block[][] }
    | { type: 'quote'; children: Block[] }
    | { type: 'code'; language: string; text: string }
    | { type: 'table'; align: Align[]; header: Inline[][]; rows: Inline[][][] }
    | { type: 'rule' }
  )

const SCHEMES = new Set(['https:', 'http:', 'mailto:', 'tel:'])
const DEVA = /[ऀ-ॿ]/

// A line that is only the start of a block, or a table's first row before its separator:
// while a reply is being written these wait, so the screen never shows a stray mark that
// jumps into a list or a table a moment later.
const BARE_MARKER = /\n[ \t]*(?:#{1,6}|[-*+]|\d{1,9}[.)]|>|`{3,}|~{3,}|\|)[ \t]*$/
// An emphasis or code mark just opened, with nothing after it yet.
const OPEN_MARK = /(^|\s)[*_~`]+$/
const TABLE_START = /(?:^|\n\n)([ \t]*\|[^\n]*\|?[ \t]*\n?)$/

/** The reply as blocks. While it is still being written (`final` false) the unfinished end is
 * tidied: an open bold or code closes, a half link shows as text, a bare marker waits. */
export function readReply(markdown: string, final = true): Block[] {
  let text = markdown.replace(/\r\n?/g, '\n')
  if (!final) {
    text = `\n${text.replace(OPEN_MARK, '$1')}`.replace(BARE_MARKER, '').replace(TABLE_START, '')
    text = closed(text.slice(1))
  }
  try {
    return blocks(Lexer.lex(text, { gfm: true }))
  } catch {
    // A reply is stored, so one that cannot be read must never break every later drawing
    // of the conversation: its words as written, in one paragraph.
    const deva = /[\u0900-\u097F]/.test(markdown)
    return [
      { type: 'paragraph', source: markdown, deva, children: [{ type: 'text', text: markdown }] },
    ]
  }
}

// A half written link or picture, "[words](https://exa", shown as its words until it closes.
const HALF_LINK = /!?\[([^\]\n]*)\]\([^)\s]*$/
const MARKS = ['`', '**', '~~', '*'] as const

/** The last block with its open marks closed, innermost first, so "**dus baje" is bold while
 * it is written instead of showing its stars. A code fence still open is left: CommonMark
 * already reads it as code to the end. */
function closed(text: string): string {
  const start = text.lastIndexOf('\n\n') + 1
  const tail = text.slice(start)
  if ((text.match(/^[ \t]*(?:```|~~~)/gm)?.length ?? 0) % 2 === 1) return text
  const open: string[] = []
  for (let i = 0; i < tail.length; ) {
    const mark = MARKS.find((m) => tail.startsWith(m, i))
    if (!mark) {
      i += 1
      continue
    }
    const before = tail[i - 1] ?? ' '
    const after = tail[i + mark.length] ?? ' '
    if (open.at(-1) === '`' && mark !== '`') {
      i += 1
      continue
    }
    // Closes the mark open last, or opens one before a word ("* " is a list's marker).
    if (open.at(-1) === mark && !/\s/.test(before)) open.pop()
    else if (!/\s/.test(after)) open.push(mark)
    i += mark.length
  }
  // A closing mark must touch the word before it: "**dus " closes as "**dus**".
  let end = tail.replace(HALF_LINK, '$1').trimEnd()
  // Half of a closing pair, "~~skip~", waits for its other half.
  const last = open.at(-1)
  if (last?.length === 2 && end.endsWith(last.charAt(0)) && !end.endsWith(last))
    end = end.slice(0, -1)
  return text.slice(0, start) + end + open.reverse().join('')
}

function blocks(tokens: Token[]): Block[] {
  const out: Block[] = []
  for (const token of tokens) {
    const block = toBlock(token)
    if (block) out.push(block)
  }
  return out
}

function toBlock(token: Token): Block | null {
  const common = { source: token.raw, deva: DEVA.test(token.raw) }
  const t = token as Tokens.Generic
  switch (token.type) {
    case 'paragraph':
    case 'text':
      return { ...common, type: 'paragraph', children: inlines(t.tokens, t.text) }
    case 'heading':
      return {
        ...common,
        type: 'heading',
        level: Math.min(t.depth, 3) as 1 | 2 | 3,
        children: inlines(t.tokens, t.text),
      }
    case 'list': {
      const list = token as Tokens.List
      return {
        ...common,
        type: 'list',
        ordered: list.ordered,
        start: typeof list.start === 'number' ? list.start : 1,
        items: list.items.map((item) => blocks(item.tokens)),
      }
    }
    case 'blockquote':
      return { ...common, type: 'quote', children: blocks(t.tokens ?? []) }
    case 'code':
      return { ...common, type: 'code', language: (t.lang ?? '').split(/\s/, 1)[0], text: t.text }
    case 'table': {
      const table = token as Tokens.Table
      return {
        ...common,
        type: 'table',
        align: table.align,
        header: table.header.map((cell) => inlines(cell.tokens, cell.text)),
        rows: table.rows.map((row) => row.map((cell) => inlines(cell.tokens, cell.text))),
      }
    }
    case 'hr':
      return { ...common, type: 'rule' }
    case 'html':
      // Shown as written, never parsed as HTML.
      return { ...common, type: 'paragraph', children: [{ type: 'text', text: token.raw.trim() }] }
    default:
      // Spaces between blocks and link definitions draw nothing.
      return null
  }
}

function inlines(tokens: Token[] | undefined, text: string): Inline[] {
  if (!tokens) return [{ type: 'text', text: decode(text) }]
  const out: Inline[] = []
  for (const token of tokens) {
    const t = token as Tokens.Generic
    switch (token.type) {
      case 'text':
        if (t.tokens?.length) out.push(...inlines(t.tokens, t.text))
        else out.push({ type: 'text', text: decode(t.text) })
        break
      case 'escape':
        out.push({ type: 'text', text: decode(t.text) })
        break
      case 'strong':
        out.push({ type: 'strong', children: inlines(t.tokens, t.text) })
        break
      case 'em':
        out.push({ type: 'emphasis', children: inlines(t.tokens, t.text) })
        break
      case 'del':
        out.push({ type: 'delete', children: inlines(t.tokens, t.text) })
        break
      case 'codespan':
        out.push({ type: 'code', text: decode(t.text) })
        break
      case 'br':
        out.push({ type: 'break' })
        break
      case 'link':
        out.push(...link(t.href, inlines(t.tokens, t.text)))
        break
      case 'image':
        out.push(
          ...link(t.href, [{ type: 'text', text: `Picture: ${decode(t.text) || 'no name'}` }]),
        )
        break
      default:
        // Inline HTML and anything else: the text as written.
        out.push({ type: 'text', text: token.raw })
    }
  }
  return out
}

/** A link only to an address of an allowed kind; anything else is its words alone. */
function link(href: string, children: Inline[]): Inline[] {
  let url: URL
  try {
    url = new URL(href)
  } catch {
    return children
  }
  if (!SCHEMES.has(url.protocol)) return children
  const host = url.protocol.startsWith('http') ? url.hostname : decoded(url.pathname)
  return [{ type: 'link', href: url.href, host, children }]
}

/** A mailto or tel address as people read it; one with a broken escape ("a%zz") as written. */
function decoded(path: string): string {
  try {
    return decodeURIComponent(path)
  } catch {
    return path
  }
}

const NAMED: Record<string, string> = {
  amp: '&',
  lt: '<',
  gt: '>',
  quot: '"',
  apos: "'",
  nbsp: ' ',
  copy: '©',
}

/** marked leaves character references in its text; the tree holds the characters. */
function decode(text: string): string {
  return text.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (whole, ref: string) => {
    if (ref[0] !== '#') return NAMED[ref.toLowerCase()] ?? whole
    const code =
      ref[1] === 'x' || ref[1] === 'X' ? Number.parseInt(ref.slice(2), 16) : Number(ref.slice(1))
    return code > 0 && code <= 0x10ffff ? String.fromCodePoint(code) : whole
  })
}

/** What the reply says with no marks: for read aloud, copy and a screen reader's label. */
export function plainText(reply: Block[]): string {
  return reply.map(blockText).filter(Boolean).join('\n\n')
}

function blockText(block: Block): string {
  switch (block.type) {
    case 'paragraph':
    case 'heading':
      return inlineText(block.children)
    case 'list':
      return block.items
        .map((item, i) => {
          const body = item.map(blockText).join('\n')
          return block.ordered ? `${block.start + i}. ${body}` : body
        })
        .join('\n')
    case 'quote':
      return block.children.map(blockText).join('\n\n')
    case 'code':
      return block.text
    case 'table':
      return [block.header, ...block.rows].map((row) => row.map(inlineText).join(', ')).join('\n')
    case 'rule':
      return ''
  }
}

function inlineText(children: Inline[]): string {
  return children
    .map((c) =>
      c.type === 'text' || c.type === 'code'
        ? c.text
        : c.type === 'break'
          ? '\n'
          : inlineText(c.children),
    )
    .join('')
}
