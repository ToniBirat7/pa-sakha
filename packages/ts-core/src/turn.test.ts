import { describe, expect, it } from 'vitest'
import { soundsFinished } from './turn'

describe('soundsFinished', () => {
  it('takes a sentence that ends', () => {
    expect(soundsFinished('Remind me to call Sita tomorrow at 10.')).toBe(true)
    expect(soundsFinished('What is on my list today?')).toBe(true)
    expect(soundsFinished('Bholi bihana Sita lai phone garnu chha.')).toBe(true)
    expect(soundsFinished('भोलि बिहान सीतालाई फोन गर्नु छ।')).toBe(true)
    expect(soundsFinished('Bholi aaucha ki?')).toBe(true)
  })

  it('waits on words that lead on, and on fillers', () => {
    expect(soundsFinished('I need to call Sita and.')).toBe(false)
    expect(soundsFinished('Remind me to, um.')).toBe(false)
    expect(soundsFinished('Bholi Sita lai phone garnu ani.')).toBe(false)
    expect(soundsFinished('भोलि सीतालाई फोन गर्नु अनि।')).toBe(false)
  })

  it('waits when the sentence has no end or trails off', () => {
    expect(soundsFinished('Remind me to call Sita')).toBe(false)
    expect(soundsFinished('Remind me to call Sita,')).toBe(false)
    expect(soundsFinished('Remind me to call Sita...')).toBe(false)
    expect(soundsFinished('')).toBe(false)
    expect(soundsFinished(' . ')).toBe(false)
  })
})
