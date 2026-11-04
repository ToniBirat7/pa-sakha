import { describe, expect, it } from 'vitest'
import { heardUpTo, readAlong, type Sentence, sentencesFrom } from './aloud'

const texts = (s: Sentence[]) => s.map((x) => x.text)

describe('sentencesFrom', () => {
  it('gives only sentences that are complete', () => {
    expect(texts(sentencesFrom('Start with Sita. Then the dent'))).toEqual(['Start with Sita. '])
    expect(texts(sentencesFrom('Start with Sita.'))).toEqual([])
    expect(texts(sentencesFrom('Start with Sita.', 0, true))).toEqual(['Start with Sita.'])
  })

  it('ends Nepali sentences and lines too', () => {
    expect(texts(sentencesFrom('ठिक छ। भोलि बिहान फोन गर्नु\nअनि'))).toEqual([
      'ठिक छ। ',
      'भोलि बिहान फोन गर्नु\n',
    ])
  })

  it('does not cut a time or a list number', () => {
    expect(texts(sentencesFrom('Call at 8.30 tomorrow. Then rest. '))).toEqual([
      'Call at 8.30 tomorrow. ',
      'Then rest. ',
    ])
    expect(texts(sentencesFrom('1. Call Sita.\n2. Buy milk.\n'))).toEqual([
      '1. Call Sita.\n',
      '2. Buy milk.\n',
    ])
  })

  it('starts where it is told, keeping offsets in the whole text', () => {
    const text = 'One here. Two there. Three'
    expect(sentencesFrom(text, 10)).toEqual([{ text: 'Two there. ', at: 10 }])
  })
})

describe('readAlong', () => {
  const run = () => {
    const said: string[] = []
    let hushed = 0
    const reader = readAlong(
      (s) => said.push(s.text.trim()),
      () => {
        hushed += 1
      },
    )
    return { said, reader, hushed: () => hushed }
  }

  it('says each sentence once, as soon as it is complete, and the rest at the end', () => {
    const { said, reader, hushed } = run()
    reader.show('Start')
    reader.show('Start with Sita.')
    expect(said).toEqual([])
    reader.show('Start with Sita. Then')
    expect(said).toEqual(['Start with Sita.'])
    reader.show('Start with Sita. Then the dentist.')
    reader.end('Start with Sita. Then the dentist.')
    expect(said).toEqual(['Start with Sita.', 'Then the dentist.'])
    expect(hushed()).toBe(0)
  })

  it('is not thrown by a final reply that only lost its trailing space', () => {
    const { said, reader, hushed } = run()
    reader.show('Done. ')
    reader.end('Done.')
    expect(said).toEqual(['Done.'])
    expect(hushed()).toBe(0)
  })

  it('stops the voice when the reply is withdrawn, and starts again', () => {
    const { said, reader, hushed } = run()
    reader.show('Let me look. Your')
    reader.show('')
    reader.show('You have two things today. ')
    expect(said).toEqual(['Let me look.', 'You have two things today.'])
    expect(hushed()).toBe(1)
  })

  it('waits through the same reply sent again from its start', () => {
    const { said, reader, hushed } = run()
    reader.show('First one. Second')
    reader.show('First')
    reader.show('First one. Second one. ')
    expect(said).toEqual(['First one.', 'Second one.'])
    expect(hushed()).toBe(0)
  })

  it('says a final reply that differs from what was said again from its start', () => {
    const { said, reader, hushed } = run()
    reader.show('Call r12 now. ')
    reader.end('Call Sita now.')
    expect(said).toEqual(['Call r12 now.', 'Call Sita now.'])
    expect(hushed()).toBe(1)
  })
})

describe('heardUpTo', () => {
  const reply = 'Sita’s birthday is on 6 December. She likes cake.'
  it('ends at the end of the word the voice stopped on', () => {
    expect(heardUpTo(reply, reply.indexOf('birthday'))).toBe('Sita’s birthday')
    expect(heardUpTo(reply, reply.indexOf('She'))).toBe('Sita’s birthday is on 6 December. She')
  })
  it('is empty before the first word and null once the last was said', () => {
    expect(heardUpTo(reply, -1)).toBe('')
    expect(heardUpTo(reply, reply.indexOf('cake'))).toBeNull()
  })
})
