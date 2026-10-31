import { type KeyboardEvent, type Ref, useEffect, useRef, useState } from 'react'

/** How long an approval is held (docs/product/voice-home-design.md): long enough that a slip
 * of the finger does nothing, short enough not to feel like a wait. */
export const HOLD_MS = 600

/** A button that acts only when held: by pointer, or by Space or Enter kept down. Letting go
 * early does nothing. A spoken yes never presses it; it only lights it (`lit`). */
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
  const timer = useRef(0)
  const stop = () => {
    window.clearTimeout(timer.current)
    setHolding(false)
  }
  const start = () => {
    if (disabled || holding) return
    setHolding(true)
    timer.current = window.setTimeout(() => {
      setHolding(false)
      onHeld()
    }, HOLD_MS)
  }
  useEffect(() => () => window.clearTimeout(timer.current), [])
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
        e.currentTarget.setPointerCapture?.(e.pointerId)
        start()
      }}
      onPointerUp={stop}
      onPointerCancel={stop}
      onPointerLeave={stop}
      onKeyDown={(e) => {
        if (!isKey(e) || e.repeat) return
        e.preventDefault()
        start()
      }}
      onKeyUp={(e) => {
        if (isKey(e)) stop()
      }}
      onClick={(e) => e.preventDefault()}
    >
      <span className="hold-fill" aria-hidden="true" />
      <span className="hold-label">{holding ? 'Keep holding' : label}</span>
    </button>
  )
}
