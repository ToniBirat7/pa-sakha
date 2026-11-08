import { describe, expect, it } from 'vitest'
import { BUSY, decisionText, failureText, statusText, UNREACHABLE } from './failures'

describe('what a person is told when a request fails', () => {
  it("says busy for a full house and never shows the API's own word for it", () => {
    expect(statusText(503, 'busy')).toBe(BUSY)
    expect(statusText(429)).toBe(BUSY)
  })

  it('passes on the reason for a refusal and nothing for a fault', () => {
    expect(statusText(422, 'Please check what you entered.')).toBe('Please check what you entered.')
    expect(statusText(500, 'KeyError')).toBe('Something went wrong. Try again.')
    expect(statusText(404)).toBe('Something went wrong. Try again.')
  })

  it('says unreachable for no answer at all', () => {
    expect(failureText(new TypeError('Failed to fetch'))).toBe(UNREACHABLE)
    const late = Object.assign(new Error('Sakha did not answer in time.'), { name: 'TimeoutError' })
    expect(failureText(late)).toBe(UNREACHABLE)
    expect(failureText(new Error('The connection dropped. Try again.'))).toBe(
      'The connection dropped. Try again.',
    )
    expect(failureText('nothing')).toBe('Something went wrong. Try again.')
  })

  it('says how an approved or rejected action ended', () => {
    expect(decisionText('executed', true)).toBe('Done.')
    expect(decisionText('failed', true)).toMatch(/could not do that/)
    expect(decisionText('pending', true)).toMatch(/paused its actions/)
    expect(decisionText('denied', false)).toBe('Left undone.')
    expect(decisionText('denied', true)).toMatch(/expired or changed/)
  })
})
