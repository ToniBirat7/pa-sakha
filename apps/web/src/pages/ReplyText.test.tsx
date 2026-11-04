// @vitest-environment jsdom
import { act, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { LinkSheet, ReplyText } from './ReplyText'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

function Page({ text, final }: { text: string; final: boolean }) {
  const [opening, setOpening] = useState<string | null>(null)
  return (
    <>
      <ReplyText text={text} final={final} onLink={setOpening} />
      {opening ? <LinkSheet href={opening} onClose={() => setOpening(null)} /> : null}
    </>
  )
}

function draw(text: string, final = true): HTMLElement {
  const host = document.createElement('div')
  document.body.append(host)
  act(() => createRoot(host).render(<Page text={text} final={final} />))
  return host
}

afterEach(() => {
  document.body.innerHTML = ''
  vi.restoreAllMocks()
})

describe('ReplyText', () => {
  it('draws lists, bold, a table in a labelled scroll region and code with a copy button', () => {
    const host = draw(
      '## Today\n\n1. **Bank** at 10\n2. Call Sita\n\n| Item | Rs |\n|--|--:|\n| Rice | 120 |\n\n```\nls\n```',
    )
    expect(host.querySelector('h3')?.textContent).toBe('Today')
    expect(host.querySelectorAll('ol li')).toHaveLength(2)
    expect(host.querySelector('strong')?.textContent).toBe('Bank')
    const region = host.querySelector('section[aria-label="Table"]')
    expect(region?.querySelector('th')?.textContent).toBe('Item')
    expect(region?.getAttribute('tabindex')).toBe('0')
    expect(host.querySelector('pre code')?.textContent).toBe('ls')
    expect(host.querySelector('.reply-copy')?.textContent).toBe('Copy')
  })

  it('never draws a picture or HTML, and links only allowed addresses', () => {
    const host = draw(
      '![x](https://evil.example/p?d=1) <img src=x onerror=alert(1)> [a](javascript:alert(1)) [b](https://example.com)',
    )
    expect(host.querySelector('img, script, iframe')).toBeNull()
    const hrefs = [...host.querySelectorAll('a')].map((a) => a.getAttribute('href'))
    expect(hrefs).toEqual(['https://evil.example/p?d=1', 'https://example.com/'])
    expect(host.textContent).toContain('Picture: x (evil.example)')
    expect(host.textContent).toContain('<img src=x onerror=alert(1)>')
  })

  it('opens a link only after the sheet shows where it goes', () => {
    const opened = vi.spyOn(window, 'open').mockReturnValue(null)
    const host = draw('See [the menu](https://example.com/m)')
    const link = host.querySelector('a') as HTMLAnchorElement
    act(() => link.click())
    expect(opened).not.toHaveBeenCalled()
    const sheet = document.querySelector('[role="dialog"]')
    expect(sheet?.textContent).toContain('https://example.com/m')
    const open = [...(sheet?.querySelectorAll('button') ?? [])].find(
      (b) => b.textContent === 'Open',
    )
    act(() => open?.click())
    expect(opened).toHaveBeenCalledWith('https://example.com/m', '_blank', 'noopener,noreferrer')
    expect(document.querySelector('[role="dialog"]')).toBeNull()
  })

  it('while written, an open bold is bold and a bare marker waits', () => {
    const host = draw('Three:\n\n1. **Ba', false)
    expect(host.querySelector('strong')?.textContent).toBe('Ba')
    expect(host.textContent).not.toContain('**')
    expect(draw('Three:\n\n1.', false).textContent).toBe('Three:')
  })
})
