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
    apiMocks.GET.mockImplementation(async (path: string) => ({
      data:
        path === '/v1/memory'
          ? { groups: [], to_confirm: [] }
          : path === '/v1/memory/episodes'
            ? days
            : [],
    }))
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
      params: { query: { limit: 500 } },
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
  })

  it('shows a plain empty state', async () => {
    const section = await render()
    expect(section.textContent).toContain('No days kept yet.')
  })
})
