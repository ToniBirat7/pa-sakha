import { describe, expect, it } from 'vitest'
import {
  acceleratorFrom,
  answeredNote,
  cardKey,
  fileName,
  keptNote,
  keysLine,
  viewFor,
} from './native'

const status = (signed_in: boolean, adult: boolean) => ({
  signed_in,
  adult,
  muted: false,
  hotkey: 'Ctrl+Alt+Space',
  starts_at_login: false,
})

describe('the pill shows one step at a time', () => {
  it('asks to sign in, then for 18+, then captures', () => {
    expect(viewFor(null)).toBe('loading')
    expect(viewFor(status(false, false))).toBe('sign-in')
    expect(viewFor(status(true, false))).toBe('adult')
    expect(viewFor(status(true, true))).toBe('capture')
  })
})

const press = (
  code: string,
  mods: Partial<Record<'ctrl' | 'alt' | 'shift' | 'meta', boolean>>,
) => ({
  code,
  ctrlKey: !!mods.ctrl,
  altKey: !!mods.alt,
  shiftKey: !!mods.shift,
  metaKey: !!mods.meta,
})

describe('a key press becomes the shortcut Rust parses', () => {
  it('spells letters, digits and named keys the way the Rust side labels them', () => {
    expect(acceleratorFrom(press('KeyK', { ctrl: true, shift: true }))).toBe('Ctrl+Shift+K')
    expect(acceleratorFrom(press('Digit1', { meta: true }))).toBe('Super+1')
    expect(acceleratorFrom(press('Space', { ctrl: true, alt: true }))).toBe('Ctrl+Alt+Space')
    expect(acceleratorFrom(press('F5', { alt: true }))).toBe('Alt+F5')
    expect(acceleratorFrom(press('BracketLeft', { ctrl: true }))).toBe('Ctrl+BracketLeft')
  })
  it('waits while only modifiers are held', () => {
    expect(acceleratorFrom(press('ControlLeft', { ctrl: true }))).toBeNull()
    expect(acceleratorFrom(press('ShiftRight', { shift: true }))).toBeNull()
    expect(acceleratorFrom(press('MetaLeft', { meta: true }))).toBeNull()
  })
})

describe('a dropped file', () => {
  it('is named by the last part of its path on any system', () => {
    expect(fileName('/home/me/Plan 2026.pdf')).toBe('Plan 2026.pdf')
    expect(fileName('C:\\Users\\me\\notes.md')).toBe('notes.md')
    expect(fileName('letter.docx')).toBe('letter.docx')
  })
  it('is reported by what Sakha could do with it', () => {
    const stored = { id: '1', pages: 1, status: 'extracted', queued: true }
    expect(keptNote(stored)).toBe('Kept. Sakha is sorting it.')
    expect(keptNote({ ...stored, queued: false })).toBe('Kept. Ask about it in chat.')
    expect(keptNote({ ...stored, status: 'no_text', queued: false })).toMatch(/a scan/)
    const photo = keptNote({ ...stored, status: 'no_text', queued: false }, 'Bill.JPG')
    expect(photo).toBe('Kept. Sakha reads a picture a little later.')
    expect(keptNote({ ...stored, status: 'failed', queued: false })).toMatch(/could not read/)
  })
})

describe('a question card in the pill', () => {
  it('takes 1 to 4 for the answers it has, o for other words and Enter to send', () => {
    expect(cardKey('1', 3)).toEqual({ pick: 0 })
    expect(cardKey('3', 3)).toEqual({ pick: 2 })
    expect(cardKey('4', 3)).toBeNull()
    expect(cardKey('5', 4)).toBeNull()
    expect(cardKey('o', 2)).toBe('other')
    expect(cardKey('Enter', 2)).toBe('send')
    expect(cardKey('x', 2)).toBeNull()
    expect(keysLine(2)).toMatch(/^1 or 2 to pick/)
    expect(keysLine(4)).toMatch(/^1 to 4 to pick/)
  })
  it('says where the reply is, and that a tap on the evening card keeps the facts', () => {
    const asked = {
      id: '1',
      header: 'Which bank',
      question: 'Which bank?',
      options: ['NIC Asia', 'Nabil'],
      multi: false,
      tainted: false,
      ritual: false,
    }
    expect(answeredNote(asked, null, false)).toBe("Answered. Sakha's reply is in chat.")
    expect(answeredNote(asked, null, true)).toMatch(/^Skipped/)
    const evening = { ...asked, ritual: true, multi: true }
    expect(answeredNote(evening, null, false)).toBe('Kept as true.')
    expect(answeredNote(evening, 'Dai is Kartik 5', false)).toMatch(/in chat/)
  })
})
