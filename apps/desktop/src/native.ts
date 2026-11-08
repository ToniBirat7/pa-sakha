import { invoke } from '@tauri-apps/api/core'

// The pill's only way out: commands in src-tauri/src/lib.rs, which hold the tokens.
export type Status = {
  signed_in: boolean
  adult: boolean
  muted: boolean
  hotkey: string
  starts_at_login: boolean
}
export type Dump = { id: string; status: string; message: string }
export type Stored = { id: string; pages: number; status: string; queued: boolean }
/** A question waiting for the person (ADR 0028), as Rust reads it from the inbox. */
export type Question = {
  id: string
  header: string
  question: string
  options: string[]
  multi: boolean
  tainted: boolean
  /** A card of facts to keep as true: the evening's, or one a dump or chat left unsure. */
  confirms: boolean
}

export type View = 'loading' | 'sign-in' | 'adult' | 'capture'

export function viewFor(status: Status | null): View {
  if (status === null) return 'loading'
  if (!status.signed_in) return 'sign-in'
  return status.adult ? 'capture' : 'adult'
}

type Keys = Pick<KeyboardEvent, 'ctrlKey' | 'altKey' | 'shiftKey' | 'metaKey' | 'code'>

const MODIFIER_CODES = /^(Control|Alt|Shift|Meta|OS)(Left|Right)?$/

/** The shortcut a key press spells, in the form Rust parses (`Ctrl+Shift+K`), or null while
 * only modifiers are held. Rust decides whether it is allowed. */
export function acceleratorFrom(keys: Keys): string | null {
  if (MODIFIER_CODES.test(keys.code)) return null
  const key = keys.code.replace(/^Key(?=[A-Z]$)/, '').replace(/^Digit(?=\d$)/, '')
  const parts = [
    keys.ctrlKey && 'Ctrl',
    keys.altKey && 'Alt',
    keys.shiftKey && 'Shift',
    keys.metaKey && 'Super',
    key,
  ]
  return parts.filter(Boolean).join('+')
}

/** The last part of a dropped file's path, on Windows or anywhere else. */
export function fileName(path: string): string {
  return path.split(/[\\/]/).pop() || path
}

/** What the pill says once a dropped file is kept. A picture is read after it is kept,
 * so having no text yet is not a fault of it. */
export function keptNote(stored: Stored, name = ''): string {
  if (stored.status === 'no_text' && /\.(jpe?g|png|webp)$/i.test(name))
    return 'Kept. Sakha reads a picture a little later.'
  if (stored.status === 'no_text') return 'Kept. Sakha cannot read a scan yet.'
  if (stored.status === 'failed') return 'Kept, but Sakha could not read it.'
  return stored.queued ? 'Kept. Sakha is sorting it.' : 'Kept. Ask about it in chat.'
}

/** What a key does on a question card (report 18, section 6.2): 1 to 4 pick that answer, o
 * opens the person's own words, Enter sends. Null leaves the key to the card. */
export type CardKey = { pick: number } | 'other' | 'send' | null

export function cardKey(key: string, options: number): CardKey {
  if (/^[1-4]$/.test(key) && Number(key) <= options) return { pick: Number(key) - 1 }
  if (key === 'o' || key === 'O') return 'other'
  return key === 'Enter' ? 'send' : null
}

/** The card's keys, said under it. */
export function keysLine(options: number): string {
  const pick = options === 1 ? '1' : options === 2 ? '1 or 2' : `1 to ${options}`
  return `${pick} to pick, o for your own words, Enter to answer, Esc for not now.`
}

/** What the pill says once a card is answered. A reply, when the answer starts one, is read in
 * chat; a card of facts starts none unless the person wrote something. */
export function answeredNote(question: Question, other: string | null, skip: boolean): string {
  if (skip) return 'Skipped. Sakha works with what it has.'
  if (question.confirms && !other) return 'Kept as true.'
  return "Answered. Sakha's reply is in chat."
}

export const native = {
  status: () => invoke<Status>('status'),
  setHotkey: (accelerator: string) => invoke<Status>('set_hotkey', { accelerator }),
  signIn: () => invoke<Status>('sign_in'),
  cancelSignIn: () => invoke<void>('cancel_sign_in'),
  confirmAdult: (noticeVersion: number) => invoke<Status>('confirm_adult', { noticeVersion }),
  capture: (text: string) => invoke<Dump>('capture', { text }),
  upload: (path: string, mine: boolean) => invoke<Stored>('upload', { path, mine }),
  questions: () => invoke<Question[]>('questions'),
  answer: (id: string, chosen: string[], other: string | null, skip: boolean) =>
    invoke<void>('answer', { id, chosen, other, skip }),
  putOff: (id: string) => invoke<string>('put_off', { id }),
  fit: (height: number) => invoke<void>('fit', { height }),
  signOut: () => invoke<Status>('sign_out'),
  hide: () => invoke<void>('hide'),
}
