import { type Ref, useImperativeHandle, useRef } from 'react'

export type LightState = 'resting' | 'listening' | 'thinking' | 'speaking' | 'choosing' | 'trouble'

export type FlameHandle = {
  /** The input level, 0 to 1, written straight to the element: no render. */
  level: (value: number) => void
  /** One beat, on each word Sakha says. */
  beat: () => void
}

/** Sakha's light, a lamp's flame drawn in CSS: it breathes at rest, grows with the voice it
 * hears, sways while thinking and beats on each spoken word (docs/product/voice-home-design.md).
 * The button around it is the one control: talk, stop, or interrupt. */
export function Flame({
  state,
  label,
  onPress,
  ref,
}: {
  state: LightState
  label: string
  onPress: () => void
  ref?: Ref<FlameHandle>
}) {
  const box = useRef<HTMLButtonElement>(null)
  useImperativeHandle(ref, () => ({
    level: (value) => box.current?.style.setProperty('--level', value.toFixed(3)),
    beat: () => {
      const el = box.current
      if (!el) return
      el.classList.remove('flame-beat')
      void el.offsetWidth // restart the animation
      el.classList.add('flame-beat')
    },
  }))
  return (
    <button
      ref={box}
      type="button"
      className={`flame flame-${state}`}
      onClick={onPress}
      aria-label={label}
    >
      <span className="flame-halo" aria-hidden="true" />
      <span className="flame-ring" aria-hidden="true" />
      <span className="flame-body" aria-hidden="true">
        <span className="flame-outer" />
        <span className="flame-inner" />
        <span className="flame-core" />
      </span>
      <span className="flame-wick" aria-hidden="true" />
    </button>
  )
}
