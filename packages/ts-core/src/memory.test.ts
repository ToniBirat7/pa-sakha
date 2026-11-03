import { describe, expect, it } from 'vitest'
import {
  auditLine,
  domainTitle,
  historyLine,
  needsSecondStep,
  parseCorePage,
  SUMMARY_EMPTY,
  sourceLine,
} from './memory'

describe('memory text', () => {
  it('asks for a second step on health, money and anything highly sensitive', () => {
    expect(needsSecondStep({ sensitivity: 'low', domain: 'health' })).toBe(true)
    expect(needsSecondStep({ sensitivity: 'low', domain: 'money' })).toBe(true)
    expect(needsSecondStep({ sensitivity: 'high', domain: 'relationships' })).toBe(true)
    expect(needsSecondStep({ sensitivity: 'low', domain: 'home' })).toBe(false)
  })
  it('titles a domain', () => {
    expect(domainTitle('daily_routine')).toBe('Daily routine')
    expect(domainTitle('work')).toBe('Work')
  })
  it('says who changed a fact and how', () => {
    const at = '2026-09-12T10:00:00Z'
    expect(historyLine({ version: 1, at, change: 'confirm', actor: 'user', reason: '' })).toMatch(
      /: Confirmed from you$/,
    )
    expect(historyLine({ version: 2, at, change: 'add', actor: 'system', reason: '' })).toMatch(
      /: Learned by Sakha$/,
    )
  })
  it('says how an action ended and why', () => {
    const at = '2026-09-12T10:00:00Z'
    expect(auditLine({ outcome: 'denied', at, reason: 'rejected by you' })).toMatch(
      /^denied, .+: rejected by you$/,
    )
    expect(auditLine({ outcome: 'executed', at, reason: '' })).toMatch(/^executed, [^:]+$/)
  })
  it('credits the words to when and where they were said', () => {
    const line = sourceLine({
      event_id: 'e1',
      text: 'I run on Saturdays',
      occurred_at: '2026-09-12T10:00:00Z',
      source: 'android',
    })
    expect(line.startsWith('You said this on ')).toBe(true)
    expect(line.endsWith('(android)')).toBe(true)
  })

  it('parses core.md into headings and plain fact lines with row ids', () => {
    const page = {
      markdown:
        '# About you\n\n## Who you are\n- lives in: Pokhara\n- job: Teacher\n\n## Goals\n- finish: thesis\n',
      line_ids: [null, null, null, 'f1', 'f2', null, null, 'f3'],
    }
    const lines = parseCorePage(page)
    expect(lines).toEqual([
      { key: 'h-2-Who you are', text: 'Who you are', heading: 'Who you are' },
      { key: 'f-f1', text: 'lives in: Pokhara', factId: 'f1' },
      { key: 'f-f2', text: 'job: Teacher', factId: 'f2' },
      { key: 'h-6-Goals', text: 'Goals', heading: 'Goals' },
      { key: 'f-f3', text: 'finish: thesis', factId: 'f3' },
    ])
  })

  it('handles empty page or missing fact lines', () => {
    expect(parseCorePage(undefined)).toEqual([])
    expect(parseCorePage({ markdown: '# About you\n', line_ids: [null] })).toEqual([])
    expect(SUMMARY_EMPTY).toBe(
      'Sakha has nothing about you yet. Tell it about your day, or add a document.',
    )
  })
})
