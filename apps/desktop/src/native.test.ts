import { describe, expect, it } from 'vitest'
import { viewFor } from './native'

const status = (signed_in: boolean, adult: boolean) => ({
  signed_in,
  adult,
  muted: false,
  hotkey: 'Ctrl+Alt+Space',
})

describe('the pill shows one step at a time', () => {
  it('asks to sign in, then for 18+, then captures', () => {
    expect(viewFor(null)).toBe('loading')
    expect(viewFor(status(false, false))).toBe('sign-in')
    expect(viewFor(status(true, false))).toBe('adult')
    expect(viewFor(status(true, true))).toBe('capture')
  })
})
