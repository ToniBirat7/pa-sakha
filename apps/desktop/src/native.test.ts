import { describe, expect, it } from 'vitest'
import { acceleratorFrom, viewFor } from './native'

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
