// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Schemas } from '../api'
import { Memory } from './Memory'

type Episode = Schemas['EpisodeView']
const apiMocks = vi.hoisted(() => ({ GET: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() }))
vi.mock('../api', () => ({
  api: apiMocks,
  must: async (call: Promise<{ data: unknown }>) => (await call).data,
  errorText: String,
}))

const episode = (id: string, day: string, quote: string): Episode => ({
  id,
  day,
  quote,
  people: [],
  places: [],
  feeling: null,
  sensitivity: 'low',
  source_event_id: `source-${id}`,
})

type Page = { limit?: number; before_day?: string; before_id?: string }

// What the API does: the newest day first, then the id, after the cursor, up to the limit.
const page = (all: Episode[], query: Page) => {
  const sorted = [...all].sort((a, b) => b.day.localeCompare(a.day) || b.id.localeCompare(a.id))
  const { before_day: day, before_id: id } = query
  const after =
    day && id ? sorted.filter((e) => e.day < day || (e.day === day && e.id < id)) : sorted
  return after.slice(0, query.limit ?? 100)
}

describe('Memory episodes', () => {
  let container: HTMLDivElement
  let root: Root
  let days: Episode[]

  beforeEach(() => {
    Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true })
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
    days = []
    apiMocks.GET.mockReset()
    apiMocks.PATCH.mockReset()
    apiMocks.DELETE.mockReset()
    apiMocks.GET.mockImplementation(
      async (path: string, options?: { params: { query: Page } }) => ({
        data:
          path === '/v1/memory'
            ? { groups: [], to_confirm: [] }
            : path === '/v1/memory/episodes'
              ? page(days, options?.params.query ?? {})
              : [],
      }),
    )
    apiMocks.DELETE.mockImplementation(
      async (_path: string, options: { params: { path: { episode_id: string } } }) => {
        days = days.filter((day) => day.id !== options.params.path.episode_id)
        return { data: undefined }
      },
    )
    apiMocks.PATCH.mockImplementation(
      async (
        _path: string,
        options: { params: { path: { episode_id: string } }; body: Schemas['EpisodeChange'] },
      ) => {
        days = days.map((day) =>
          day.id === options.params.path.episode_id
            ? {
                ...day,
                day: options.body.day ?? day.day,
                people: options.body.people ?? day.people,
                places: options.body.places ?? day.places,
                feeling: options.body.feeling ?? null,
              }
            : day,
        )
        return { data: days.find((day) => day.id === options.params.path.episode_id) }
      },
    )
  })

  afterEach(async () => {
    await act(async () => root.unmount())
    container.remove()
  })

  const render = async () => {
    await act(async () => root.render(<Memory />))
    const section = container.querySelector('[aria-label="Days you told Sakha about"]')
    if (!section) throw new Error(container.innerHTML)
    return section as HTMLElement
  }

  it('shows the newest day first, with its details and sensitive marker', async () => {
    const newer = episode('newer', '2026-10-12', 'I met Sita.')
    newer.people = ['Sita']
    newer.places = ['Patan']
    newer.feeling = 'Happy'
    newer.sensitivity = 'high'
    days = [episode('older', '2026-10-11', 'I walked with Mira.'), newer]
    const section = await render()

    expect(apiMocks.GET).toHaveBeenCalledWith('/v1/memory/episodes', {
      params: { query: { limit: 100 } },
    })
    expect([...section.querySelectorAll('blockquote p')].map((line) => line.textContent)).toEqual([
      'I met Sita.',
      'I walked with Mira.',
    ])
    expect(section.querySelector('li strong')?.textContent).toContain('12')
    expect(section.textContent).toContain('People: Sita')
    expect(section.textContent).toContain('Places: Patan')
    expect(section.textContent).toContain('Feeling: Happy')
    expect(section.textContent).toContain('sensitive')
  })

  it('shows a hundred days and loads the earlier ones on request', async () => {
    const day = (n: number) =>
      `2026-0${1 + Math.floor(n / 28)}-${String(1 + (n % 28)).padStart(2, '0')}`
    days = Array.from({ length: 150 }, (_, n) =>
      episode(`e${String(n).padStart(3, '0')}`, day(n), `quote ${n}`),
    )
    const section = await render()
    const shown = () => section.querySelectorAll('blockquote p').length
    const more = () =>
      [...section.querySelectorAll('button')].find((b) => b.textContent === 'Show earlier days')
    expect(shown()).toBe(100)

    await act(async () => more()?.click())
    expect(shown()).toBe(150)
    expect(more()).toBeUndefined()
    const quotes = [...section.querySelectorAll('blockquote p')].map((line) => line.textContent)
    expect(new Set(quotes).size).toBe(150)
    expect(apiMocks.GET).toHaveBeenLastCalledWith('/v1/memory/episodes', {
      params: {
        query: {
          limit: 100,
          before_day: page(days, {})[99]?.day,
          before_id: page(days, {})[99]?.id,
        },
      },
    })
  })

  it('deletes one day and removes its row', async () => {
    days = [episode('remove', '2026-10-12', 'I met Sita.')]
    const section = await render()
    const button = section.querySelector(
      'button[aria-label^="Delete the day of"]',
    ) as HTMLButtonElement

    await act(async () => button.click())

    expect(apiMocks.DELETE).toHaveBeenCalledWith('/v1/memory/episodes/{episode_id}', {
      params: { path: { episode_id: 'remove' } },
    })
    expect(section.textContent).not.toContain('I met Sita.')
    expect(section.textContent).toContain('No days kept yet.')
  })

  it('corrects the feeling while keeping the original quote', async () => {
    days = [episode('correct', '2026-10-12', 'I met Sita.')]
    const section = await render()
    const correct = section.querySelector(
      'button[aria-label^="Correct the day of"]',
    ) as HTMLButtonElement
    await act(async () => correct.click())

    const feeling = [...section.querySelectorAll('label')]
      .find((label) => label.textContent?.includes('Feeling'))
      ?.querySelector('input') as HTMLInputElement
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set
    await act(async () => {
      setValue?.call(feeling, 'Relieved')
      feeling.dispatchEvent(new Event('input', { bubbles: true }))
    })
    const save = [...section.querySelectorAll('button')].find(
      (button) => button.textContent === 'Save',
    )
    await act(async () => save?.click())

    expect(apiMocks.PATCH).toHaveBeenCalledWith('/v1/memory/episodes/{episode_id}', {
      params: { path: { episode_id: 'correct' } },
      body: { day: '2026-10-12', people: [], places: [], feeling: 'Relieved' },
    })
    expect(section.textContent).toContain('Feeling: Relieved')
    expect(section.textContent).toContain('I met Sita.')
    expect(section.querySelector('input[type="date"]')).toBeNull()
  })

  it('keeps a rejected correction open with its draft and shows the error', async () => {
    days = [episode('correct', '2026-10-12', 'I met Sita.')]
    let rejectCorrection: (reason: Error) => void = () => {}
    apiMocks.PATCH.mockImplementationOnce(
      () =>
        new Promise((_resolve, reject) => {
          rejectCorrection = reject
        }),
    )
    const section = await render()
    await act(async () => {
      section.querySelector<HTMLButtonElement>('button[aria-label^="Correct the day of"]')?.click()
    })
    const feeling = [...section.querySelectorAll('label')]
      .find((label) => label.textContent?.includes('Feeling'))
      ?.querySelector('input') as HTMLInputElement
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set
    await act(async () => {
      setValue?.call(feeling, 'Relieved')
      feeling.dispatchEvent(new Event('input', { bubbles: true }))
    })

    await act(async () => {
      ;[...section.querySelectorAll('button')]
        .find((button) => button.textContent === 'Save')
        ?.click()
    })
    expect(section.querySelector('input[type="date"]')).not.toBeNull()
    expect(feeling.value).toBe('Relieved')

    await act(async () => rejectCorrection(new Error('Correction rejected')))
    expect(container.querySelector('[role="alert"]')?.textContent).toContain('Correction rejected')
    expect(section.querySelector('input[type="date"]')).not.toBeNull()
    expect(feeling.value).toBe('Relieved')
  })

  it('limits the correction day to today in the local calendar', async () => {
    days = [episode('correct', '2026-10-12', 'I met Sita.')]
    const section = await render()
    await act(async () => {
      section.querySelector<HTMLButtonElement>('button[aria-label^="Correct the day of"]')?.click()
    })
    const today = new Date()
    const expected = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`
    expect(section.querySelector('input[type="date"]')?.getAttribute('max')).toBe(expected)
  })

  it('names actions with the day and the start of each quote', async () => {
    days = [
      episode('patan', '2026-10-12', 'Went to Patan with Sita and her family.'),
      episode('market', '2026-10-12', 'Bought rice at the market with Mira.'),
    ]
    const section = await render()
    const correct = [...section.querySelectorAll('button[aria-label^="Correct the day of"]')]
    const remove = [...section.querySelectorAll('button[aria-label^="Delete the day of"]')]

    expect(correct.map((button) => button.getAttribute('aria-label'))).toEqual([
      'Correct the day of Oct 12, 2026: Went to Patan with Sita and',
      'Correct the day of Oct 12, 2026: Bought rice at the market with',
    ])
    expect(remove.map((button) => button.getAttribute('aria-label'))).toEqual([
      'Delete the day of Oct 12, 2026: Went to Patan with Sita and',
      'Delete the day of Oct 12, 2026: Bought rice at the market with',
    ])
  })

  it('shows a plain empty state', async () => {
    const section = await render()
    expect(section.textContent).toContain('No days kept yet.')
  })
})
