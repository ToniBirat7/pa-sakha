import { describe, expect, it } from 'vitest'
import type { Schemas } from './api'
import { itemMeta, kindLabel, tomorrowMorning } from './items'

const item = (over: Partial<Schemas['ItemOut']>): Schemas['ItemOut'] => ({
  id: 'i1',
  kind: 'task',
  status: 'open',
  title: 'Pay rent',
  person: null,
  due_at: null,
  all_day: false,
  remind_at: null,
  direction: null,
  ...over,
})

describe('items', () => {
  it('names the kind and who owes whom', () => {
    expect(kindLabel('commitment')).toBe('Promise')
    expect(kindLabel('other')).toBe('other')
    expect(itemMeta(item({}))).toBe('Task')
    expect(itemMeta(item({ kind: 'commitment', person: 'Sita', direction: 'they_owe' }))).toBe(
      'Promise · Sita owes you',
    )
    expect(itemMeta(item({ person: 'Ram', direction: 'i_owe' }))).toBe('Task · Ram')
  })
  it('adds the due date when there is one', () => {
    const meta = itemMeta(item({ due_at: '2026-10-02T09:00:00Z', all_day: true }))
    expect(meta.startsWith('Task · ')).toBe(true)
    expect(meta).toContain('2026')
  })
  it('snoozes to nine the next morning, local time', () => {
    const at = new Date(tomorrowMorning(new Date(2026, 8, 30, 22, 15)))
    expect([at.getFullYear(), at.getMonth(), at.getDate(), at.getHours(), at.getMinutes()]).toEqual(
      [2026, 9, 1, 9, 0],
    )
  })
})
