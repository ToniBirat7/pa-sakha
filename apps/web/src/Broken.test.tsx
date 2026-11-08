// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Broken } from './Broken'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

function Throws(): never {
  throw new URIError('URI malformed')
}

afterEach(() => {
  document.body.innerHTML = ''
  vi.restoreAllMocks()
})

describe('Broken', () => {
  it('shows what broke instead of a blank page', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const host = document.createElement('div')
    document.body.append(host)
    act(() =>
      createRoot(host).render(
        <Broken>
          <Throws />
        </Broken>,
      ),
    )
    expect(host.textContent).toContain('This page stopped working.')
    expect(host.querySelector('button')?.textContent).toBe('Open it again')
  })

  it('draws the app when nothing broke', () => {
    const host = document.createElement('div')
    document.body.append(host)
    act(() =>
      createRoot(host).render(
        <Broken>
          <p>the app</p>
        </Broken>,
      ),
    )
    expect(host.textContent).toBe('the app')
  })
})
