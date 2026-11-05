import { type KeyboardEvent, type Ref, useEffect, useRef, useState } from 'react'

/** How long an approval is held (docs/product/voice-home-design.md): long enough that a slip
 * of the finger does nothing, short enough not to feel like a wait. */
export const HOLD_MS = 600

/** How long a second press from a screen reader still counts. */
export const SURE_MS = 6000

/** A button that acts only when held: by pointer, or by Space or Enter kept down. Letting go
 * early does nothing. A spoken yes never presses it; it only lights it (`lit`). A screen
 * reader or switch cannot hold: its click (no pointer, no key down) asks for a second press,
 * which acts. */
export function HoldButton({
  label,
  disabled = false,
  lit = false,
  onHeld,
  ref,
}: {
  label: string
  disabled?: boolean
  lit?: boolean
  onHeld: () => void
  ref?: Ref<HTMLButtonElement>
}) {
  const [holding, setHolding] = useState(false)
  const [asked, setAsked] = useState(false)
  const timer = useRef(0)
  const askedTimer = useRef(0)
  const ours = useRef(false) // the click that follows our own pointer or key handling
  const stop = () => {
    window.clearTimeout(timer.current)
    setHolding(false)
    window.setTimeout(() => {
      ours.current = false // after the click that follows (Enter's never comes)
    })
  }
  const start = () => {
    if (disabled || holding) return
    setHolding(true)
    timer.current = window.setTimeout(() => {
      setHolding(false)
      onHeld()
    }, HOLD_MS)
  }
  useEffect(
    () => () => {
      window.clearTimeout(timer.current)
      window.clearTimeout(askedTimer.current)
    },
    [],
  )
  const pressed = () => {
    if (disabled) return
    window.clearTimeout(askedTimer.current)
    if (asked) {
      setAsked(false)
      onHeld()
      return
    }
    setAsked(true)
    askedTimer.current = window.setTimeout(() => setAsked(false), SURE_MS)
  }
  const isKey = (e: KeyboardEvent) => e.key === ' ' || e.key === 'Enter'
  return (
    <button
      ref={ref}
      type="button"
      className={`hold${holding ? ' hold-holding' : ''}${lit ? ' hold-lit' : ''}`}
      style={{ '--hold-ms': `${HOLD_MS}ms` } as React.CSSProperties}
      disabled={disabled}
      aria-label={`${label} (hold)`}
      onPointerDown={(e) => {
        ours.current = true
        e.currentTarget.setPointerCapture?.(e.pointerId)
        start()
      }}
      onPointerUp={stop}
      onPointerCancel={stop}
      onPointerLeave={stop}
      onKeyDown={(e) => {
        if (!isKey(e) || e.repeat) return
        ours.current = true
        e.preventDefault()
        start()
      }}
      onKeyUp={(e) => {
        if (isKey(e)) stop()
      }}
      onClick={(e) => {
        e.preventDefault()
        if (ours.current) ours.current = false
        else pressed()
      }}
    >
      <span className="hold-fill" aria-hidden="true" />
      <span className="hold-label">
        {holding ? 'Keep holding' : asked ? `Press again to ${label.toLowerCase()}` : label}
      </span>
      <span className="app-visually-hidden" aria-live="polite">
        {asked ? `Press again to ${label.toLowerCase()}.` : ''}
      </span>
    </button>
  )
}
