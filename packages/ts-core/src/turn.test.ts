import { describe, expect, it } from 'vitest'
import { DUMP_QUIET_MS, quietToEnd, SETTLED_MS, soundsFinished } from './turn'

describe('soundsFinished', () => {
  it('takes a question that ends', () => {
    expect(soundsFinished('What is on my list today?')).toBe(true)
    expect(soundsFinished('Bholi aaucha ki?')).toBe(true)
    expect(soundsFinished('Bholi Sita aaucha ki.')).toBe(true)
    expect(soundsFinished('भोलि सीता आउँछ कि।')).toBe(true)
    expect(soundsFinished('Tyo thik ho?')).toBe(true)
  })

  it('waits after a statement, which a thought-pause may continue', () => {
    expect(soundsFinished('Remind me to call Sita tomorrow at 10.')).toBe(false)
    expect(soundsFinished('Bholi bihana Sita lai phone garnu chha.')).toBe(false)
    expect(soundsFinished('भोलि बिहान सीतालाई फोन गर्नु छ।')).toBe(false)
  })

  it('waits on words that lead on, and on fillers', () => {
    expect(soundsFinished('I need to call Sita and?')).toBe(false)
    expect(soundsFinished('Remind me to, um?')).toBe(false)
    expect(soundsFinished('Bholi Sita lai phone garnu ani?')).toBe(false)
    expect(soundsFinished('भोलि सीतालाई फोन गर्नु अनि?')).toBe(false)
  })

  it('waits when the sentence has no end or trails off', () => {
    expect(soundsFinished('Is Sita coming')).toBe(false)
    expect(soundsFinished('Is Sita coming,')).toBe(false)
    expect(soundsFinished('Is Sita coming...')).toBe(false)
    expect(soundsFinished('')).toBe(false)
    expect(soundsFinished(' . ')).toBe(false)
  })
})

describe('quietToEnd', () => {
  it('waits the full silence, less after finished words, and longer in a dump', () => {
    expect(quietToEnd(4000, false, 1200)).toBe(1200)
    expect(quietToEnd(4000, true, 1200)).toBe(SETTLED_MS)
    // After 20 s of talking a finished sentence is a pause in a dump, not the end of it.
    expect(quietToEnd(20_000, true, 1200)).toBe(DUMP_QUIET_MS)
    expect(quietToEnd(45_000, false, 1200)).toBe(DUMP_QUIET_MS)
  })
})
