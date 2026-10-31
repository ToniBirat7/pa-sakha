import { redirectSystemPath } from '../app/+native-intent'

describe('incoming links', () => {
  it('never routes the sign-in redirect to a screen', () => {
    const back = 'app.pasakha://oauth/callback?code=c1&state=s1'
    expect(redirectSystemPath({ path: back, initial: false })).toBeNull()
    expect(redirectSystemPath({ path: back, initial: true })).toBe('/')
  })
  it('never routes the voice assistant shortcut to an unmatched screen', () => {
    const listen = 'app.pasakha:/listen'
    expect(redirectSystemPath({ path: listen, initial: false })).toBeNull()
    expect(redirectSystemPath({ path: listen, initial: true })).toBe('/')
  })
  it('leaves other links alone', () => {
    expect(redirectSystemPath({ path: '/memory', initial: false })).toBe('/memory')
  })
})
