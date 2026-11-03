import { describe, expect, it } from 'vitest'
import { createApi } from './api'
import {
  isSpokenApprovalYes,
  parseSpokenChoice,
  spokenTurnText,
  voiceClock,
  voiceLangForText,
} from './voice'

const TWO_OPTIONS = ['The dentist on Tuesday', 'The review with Prakash'] as const
const FIVE_OPTIONS = [
  'Morning walk',
  'Pay electricity bill',
  'Call Sita didi',
  'Finish grant report',
  'Buy vegetables in Patan',
] as const
const NEPALI_OPTIONS = ['मंगलबार दाँतको डाक्टर', 'प्रकाशसँग समीक्षा बैठक', 'आमाको औषधि किन्ने'] as const

describe('parseSpokenChoice', () => {
  it('matches English ordinals, cardinals, and numbered phrases', () => {
    expect(parseSpokenChoice('1', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('2', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('one', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('two', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('first', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('the first one', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('The First One.', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('second', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('the second one', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('option 1', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('option two', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('number 2', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('number one', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('choice 2', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('third', FIVE_OPTIONS)).toBe('Call Sita didi')
    expect(parseSpokenChoice('the third one', FIVE_OPTIONS)).toBe('Call Sita didi')
    expect(parseSpokenChoice('fourth', FIVE_OPTIONS)).toBe('Finish grant report')
    expect(parseSpokenChoice('option 4', FIVE_OPTIONS)).toBe('Finish grant report')
    expect(parseSpokenChoice('fifth', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('number 5', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('last', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('the last one', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('please choose the first one', TWO_OPTIONS)).toBe(
      'The dentist on Tuesday',
    )
  })

  it('matches romanized Nepali and Hindi ordinals and cardinals', () => {
    expect(parseSpokenChoice('pahilo', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('pahila', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('pehla', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('pahilo wota', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('ek', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('ek number', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('dosro', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('dusra', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('doosra', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('dosro wota', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('dui', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('do', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('dui number', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('tesro', FIVE_OPTIONS)).toBe('Call Sita didi')
    expect(parseSpokenChoice('tisra', FIVE_OPTIONS)).toBe('Call Sita didi')
    expect(parseSpokenChoice('tin', FIVE_OPTIONS)).toBe('Call Sita didi')
    expect(parseSpokenChoice('teen', FIVE_OPTIONS)).toBe('Call Sita didi')
    expect(parseSpokenChoice('chautho', FIVE_OPTIONS)).toBe('Finish grant report')
    expect(parseSpokenChoice('char', FIVE_OPTIONS)).toBe('Finish grant report')
    expect(parseSpokenChoice('pachau', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('paanch', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('antim', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('aakhiri', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('pahilo gara', TWO_OPTIONS)).toBe('The dentist on Tuesday')
  })

  it('matches Devanagari Nepali and Hindi ordinals, cardinals, and digits', () => {
    expect(parseSpokenChoice('१', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('२', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('३', FIVE_OPTIONS)).toBe('Call Sita didi')
    expect(parseSpokenChoice('४', FIVE_OPTIONS)).toBe('Finish grant report')
    expect(parseSpokenChoice('५', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('पहिलो', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('पहिला', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('पहला', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('एक', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('नम्बर १', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('विकल्प एक', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('दोस्रो', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('दुसरा', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('दूसरा', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('दुई', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('दो', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('नम्बर २', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('विकल्प दुई', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('तेस्रो', FIVE_OPTIONS)).toBe('Call Sita didi')
    expect(parseSpokenChoice('तीसरा', FIVE_OPTIONS)).toBe('Call Sita didi')
    expect(parseSpokenChoice('तीन', FIVE_OPTIONS)).toBe('Call Sita didi')
    expect(parseSpokenChoice('चौथो', FIVE_OPTIONS)).toBe('Finish grant report')
    expect(parseSpokenChoice('चार', FIVE_OPTIONS)).toBe('Finish grant report')
    expect(parseSpokenChoice('पाँचौं', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('पाँच', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('अन्तिम', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('आखिरी', FIVE_OPTIONS)).toBe('Buy vegetables in Patan')
    expect(parseSpokenChoice('पहिलो।', NEPALI_OPTIONS)).toBe('मंगलबार दाँतको डाक्टर')
    expect(parseSpokenChoice('दोस्रो छान्नुहोस्', NEPALI_OPTIONS)).toBe('प्रकाशसँग समीक्षा बैठक')
  })

  it('matches an option by its own words or unique keywords across scripts', () => {
    expect(parseSpokenChoice('The dentist on Tuesday', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('dentist', TWO_OPTIONS)).toBe('The dentist on Tuesday')
    expect(parseSpokenChoice('Prakash', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('review with prakash', TWO_OPTIONS)).toBe('The review with Prakash')
    expect(parseSpokenChoice('electricity bill', FIVE_OPTIONS)).toBe('Pay electricity bill')
    expect(parseSpokenChoice('Sita didi', FIVE_OPTIONS)).toBe('Call Sita didi')
    expect(parseSpokenChoice('दाँतको डाक्टर', NEPALI_OPTIONS)).toBe('मंगलबार दाँतको डाक्टर')
    expect(parseSpokenChoice('औषधि', NEPALI_OPTIONS)).toBe('आमाको औषधि किन्ने')
  })

  it('returns null when out of range, ambiguous, empty, or unmatched', () => {
    expect(parseSpokenChoice('', TWO_OPTIONS)).toBeNull()
    expect(parseSpokenChoice('   ...  ', TWO_OPTIONS)).toBeNull()
    expect(parseSpokenChoice('first', [])).toBeNull()
    expect(parseSpokenChoice('3', TWO_OPTIONS)).toBeNull()
    expect(parseSpokenChoice('third', TWO_OPTIONS)).toBeNull()
    expect(parseSpokenChoice('tesro', TWO_OPTIONS)).toBeNull()
    expect(parseSpokenChoice('तेस्रो', TWO_OPTIONS)).toBeNull()
    expect(parseSpokenChoice('the', TWO_OPTIONS)).toBeNull()
    expect(parseSpokenChoice('something completely different', TWO_OPTIONS)).toBeNull()
    expect(
      parseSpokenChoice('meeting', ['Morning meeting with Sita', 'Evening meeting with Ram']),
    ).toBeNull()
  })

  it('matches an option only as whole words, so a spoken sentence does not pick by accident', () => {
    expect(parseSpokenChoice('not now', ['Yes', 'No'])).toBeNull()
    expect(parseSpokenChoice("I don't know", ['Yes', 'No'])).toBeNull()
    expect(parseSpokenChoice('no, not that', ['Yes', 'No'])).toBe('No')
    expect(parseSpokenChoice('the morning walk, please', FIVE_OPTIONS)).toBe('Morning walk')
    expect(parseSpokenChoice('walking', FIVE_OPTIONS)).toBeNull()
  })
})

describe('isSpokenApprovalYes', () => {
  it('recognizes affirmative words in English, romanized Nepali/Hindi, and Devanagari, and rejects no', () => {
    expect(isSpokenApprovalYes('yes')).toBe(true)
    expect(isSpokenApprovalYes('Approve')).toBe(true)
    expect(isSpokenApprovalYes('hunchha')).toBe(true)
    expect(isSpokenApprovalYes('thik chha')).toBe(true)
    expect(isSpokenApprovalYes('हुन्छ')).toBe(true)
    expect(isSpokenApprovalYes('ठीक छ')).toBe(true)
    expect(isSpokenApprovalYes('no')).toBe(false)
    expect(isSpokenApprovalYes('reject')).toBe(false)
    expect(isSpokenApprovalYes('hudaina')).toBe(false)
    expect(isSpokenApprovalYes('हुँदैन')).toBe(false)
  })
})

describe('voiceLangForText and spokenTurnText', () => {
  it('picks ne-NP for Devanagari and en-US for Latin script', () => {
    expect(voiceLangForText('भोलि बिहान ९ बजे')).toBe('ne-NP')
    expect(voiceLangForText('Start with the first thing on your list.')).toBe('en-US')
    expect(voiceLangForText('Bholi Sita lai phone garne')).toBe('en-US')
  })

  it('formats reply, numbered question options, and approval prompt', () => {
    const out = spokenTurnText(
      'Which meeting should I move?',
      [{ question: 'Pick one:', options: ['Dentist', 'Review'] }],
      [{ tool: 'forget_fact', reason: 'Remove stored fact' }],
    )
    expect(out).toContain('Which meeting should I move?')
    expect(out).toContain('Option 1: Dentist. Option 2: Review.')
    expect(out).toContain(
      'Approval needed for forget fact: Remove stored fact. Tap Approve to confirm, or Reject to cancel.',
    )
  })
})

describe('voiceClock', () => {
  function posts() {
    const sent: unknown[] = []
    const api = createApi({
      baseUrl: 'http://api.test',
      fetch: (async (input: Request) => {
        sent.push({ path: new URL(input.url).pathname, body: await input.json() })
        return new Response(null, { status: 204 })
      }) as unknown as typeof fetch,
    })
    return { api, sent }
  }

  it('sends each stage once, from the end of speech, with no words in it', async () => {
    const { api, sent } = posts()
    let at = 1000
    const clock = voiceClock('web', () => at)
    at = 1900
    clock.mark('heard_ms')
    at = 2500
    clock.mark('written_ms')
    at = 2600
    clock.mark('written_ms') // a later piece of the reply does not move it
    at = 3200
    clock.mark('sounded_ms')
    at = 130_000
    clock.mark('total_ms') // longer than the API keeps: left out
    clock.send(api)
    clock.send(api)
    await new Promise((done) => setTimeout(done, 0))
    expect(sent).toEqual([
      {
        path: '/v1/voice/timings',
        body: {
          platform: 'web',
          transport: 'clip',
          heard_ms: 900,
          written_ms: 1500,
          sounded_ms: 2200,
        },
      },
    ])
  })

  it('sends nothing before the words came back', async () => {
    const { api, sent } = posts()
    voiceClock('android', () => 0).send(api)
    await new Promise((done) => setTimeout(done, 0))
    expect(sent).toEqual([])
  })
})
