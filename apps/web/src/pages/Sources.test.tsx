// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Sources } from './Sources'

const apiMocks = vi.hoisted(() => ({ PATCH: vi.fn(), DELETE: vi.fn() }))
vi.mock('../api', () => ({
  api: apiMocks,
  must: async (call: Promise<{ data: unknown }>) => (await call).data,
  errorText: String,
}))

const CITED = [
  { fact_id: 'f1', subject: 'Sita', predicate: 'birthday', value: '12 October' },
  { fact_id: 'f2', subject: 'Sita', predicate: 'lives in', value: 'Pokhara' },
]

describe('What Sakha used (Sources)', () => {
  let container: HTMLDivElement
  let root: Root

  beforeEach(() => {
    Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true })
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
    apiMocks.PATCH.mockReset().mockResolvedValue({ data: {} })
    apiMocks.DELETE.mockReset().mockResolvedValue({ data: undefined })
  })

  afterEach(async () => {
    await act(async () => root.unmount())
    container.remove()
  })

  const button = (name: string) => {
    const found = [...container.querySelectorAll('button')].find(
      (b) => (b.getAttribute('aria-label') ?? b.textContent) === name,
    )
    if (!found) throw new Error(`no button ${name}: ${container.innerHTML}`)
    return found
  }
  const click = (name: string) => act(async () => button(name).click())

  it('lists each cited fact in words', async () => {
    await act(async () => root.render(<Sources citations={CITED} onClose={() => {}} />))
    expect(container.querySelector('[role="dialog"]')?.textContent).toContain('What Sakha used')
    expect(container.textContent).toContain('Sita birthday 12 October')
    expect(container.textContent).toContain('Sita lives in Pokhara')
  })

  it('forgets a fact only after a second click, and drops it from the list', async () => {
    await act(async () => root.render(<Sources citations={CITED} onClose={() => {}} />))
    await click('Forget Sita lives in Pokhara')
    expect(apiMocks.DELETE).not.toHaveBeenCalled()
    await click('Forget it')
    expect(apiMocks.DELETE).toHaveBeenCalledWith('/v1/memory/facts/{fact_id}', {
      params: { path: { fact_id: 'f2' } },
    })
    expect(container.textContent).not.toContain('Sita lives in Pokhara')
    expect(container.textContent).toContain('Sita birthday 12 October')
  })

  it('corrects a value and shows the new one', async () => {
    await act(async () => root.render(<Sources citations={CITED} onClose={() => {}} />))
    await click('Correct Sita birthday 12 October')
    const input = container.querySelector('input')
    if (!input) throw new Error('no input')
    await act(async () => {
      const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set
      set?.call(input, '14 October')
      input.dispatchEvent(new Event('input', { bubbles: true }))
    })
    await click('Save')
    expect(apiMocks.PATCH).toHaveBeenCalledWith('/v1/memory/facts/{fact_id}', {
      params: { path: { fact_id: 'f1' } },
      body: { value: '14 October' },
    })
    expect(container.textContent).toContain('Sita birthday 14 October')
  })
})
