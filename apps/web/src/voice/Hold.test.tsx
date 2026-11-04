// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { HOLD_MS, HoldButton, SURE_MS } from './Hold'

describe('Hold to approve', () => {
  let container: HTMLDivElement
  let root: Root
  const held = vi.fn()

  beforeEach(async () => {
    Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true })
    vi.useFakeTimers()
    held.mockReset()
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
    await act(async () => root.render(<HoldButton label="Approve" onHeld={held} />))
  })

  afterEach(async () => {
    await act(async () => root.unmount())
    container.remove()
    vi.useRealTimers()
  })

  const button = () => container.querySelector('button') as HTMLButtonElement

  it('acts on a key held down, not on one let go early', async () => {
    const key = (type: string) =>
      button().dispatchEvent(new KeyboardEvent(type, { key: 'Enter', bubbles: true }))
    await act(async () => key('keydown'))
    await act(async () => vi.advanceTimersByTime(HOLD_MS / 2))
    await act(async () => key('keyup'))
    await act(async () => vi.advanceTimersByTime(HOLD_MS))
    expect(held).not.toHaveBeenCalled()

    await act(async () => key('keydown'))
    await act(async () => vi.advanceTimersByTime(HOLD_MS))
    expect(held).toHaveBeenCalledOnce()
  })

  it('asks a screen reader, which cannot hold, for a second press', async () => {
    await act(async () => button().click()) // a click with no pointer or key down
    expect(held).not.toHaveBeenCalled()
    expect(button().textContent).toContain('Press again to approve')

    await act(async () => button().click())
    expect(held).toHaveBeenCalledOnce()
  })

  it('forgets the first press after a while', async () => {
    await act(async () => button().click())
    await act(async () => vi.advanceTimersByTime(SURE_MS))
    expect(button().textContent).not.toContain('Press again')
    await act(async () => button().click())
    expect(held).not.toHaveBeenCalled()
  })
})
