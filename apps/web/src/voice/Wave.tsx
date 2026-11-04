import { wave } from '@pa-sakha/ui'
import { type Ref, useEffect, useImperativeHandle, useRef } from 'react'

export type LightState = 'resting' | 'listening' | 'thinking' | 'speaking' | 'choosing' | 'trouble'

export type WaveHandle = {
  /** The input level, 0 to 1: read by the next frame, no render. */
  level: (value: number) => void
  /** One beat, on each word Sakha says (the device voice gives no level of its own). */
  beat: () => void
}

const rgb = (hex: string) =>
  [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16)).join(',')

// Four harmonics under a Gaussian window (docs/product/design-system.md).
const HARMONICS = [
  { a: 1.0, f: 1.2, v: 1.5, color: rgb(wave.marigold), alpha: 0.55, warm: true },
  { a: 0.7, f: 2.4, v: -2.1, color: rgb(wave.rose), alpha: 0.38, warm: false },
  { a: 0.45, f: 3.8, v: 3.2, color: rgb(wave.sky), alpha: 0.32, warm: false },
  { a: 0.25, f: 5.6, v: -4.0, color: rgb(wave.marigold), alpha: 0.3, warm: true },
]
const SKY = rgb(wave.sky)
const ATTACK_S = 0.02
const RELEASE_S = 0.12
// At rest the wave only breathes: painted about 15 times a second, not 60 (a canvas drawn every
// frame for as long as the page was open cost the battery and the main thread).
const CALM_FRAME_MS = 66

/** Sakha's listening wave, drawn on a canvas each frame. The button around it is the one
 * control: talk, stop, or interrupt. */
export function Wave({
  state,
  label,
  onPress,
  ref,
}: {
  state: LightState
  label: string
  onPress: () => void
  ref?: Ref<WaveHandle>
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const input = useRef(0)
  const stateRef = useRef(state)
  stateRef.current = state

  useImperativeHandle(ref, () => ({
    level: (value) => {
      input.current = Math.max(0, Math.min(1, value))
    },
    beat: () => {
      input.current = 0.85
    },
  }))

  useEffect(() => {
    const el = canvas.current
    const ctx = el?.getContext('2d')
    if (!el || !ctx) return
    const still = window.matchMedia('(prefers-reduced-motion: reduce)')
    let frame = 0
    let level = 0
    let last = performance.now()
    const start = last
    let painted = 0
    let paintedState = ''

    const size = () => {
      const ratio = window.devicePixelRatio || 1
      el.width = Math.round(el.clientWidth * ratio)
      el.height = Math.round(el.clientHeight * ratio)
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
    }
    const observer = new ResizeObserver(() => {
      size()
      paintedState = '' // a new size clears the canvas: paint again
    })
    observer.observe(el)
    size()

    const draw = (now: number) => {
      frame = requestAnimationFrame(draw)
      const dt = Math.min(0.05, (now - last) / 1000)
      last = now
      const t = (now - start) / 1000
      const s = stateRef.current
      const think = s === 'thinking'
      const reduce = still.matches
      const calm = s === 'resting' || s === 'choosing' || s === 'trouble'
      let goal = input.current
      if (s === 'resting' || s === 'choosing')
        goal = reduce ? 0.06 : 0.06 + 0.04 * Math.sin(t * Math.PI * 0.5) // no breathing when still
      else if (think) goal = 0.12
      else if (s === 'trouble') goal = 0.03
      else if (s === 'speaking') input.current *= Math.exp(-dt / 0.18) // a beat fades
      const moved = Math.abs(goal - level) > 0.002
      level += (goal - level) * (1 - Math.exp(-dt / (goal > level ? ATTACK_S : RELEASE_S)))
      if (calm && s === paintedState) {
        if (reduce && !moved) return // a still wave at rest is painted once
        if (now - painted < CALM_FRAME_MS) return
      }
      painted = now
      paintedState = s

      const w = el.clientWidth
      const h = el.clientHeight
      const mid = h * 0.58
      const sigma = w * (think ? 0.16 : 0.3)
      const amp = (think ? 10 : 6) + (reduce ? 10 : level * h * 0.42)
      const tt = reduce ? 0 : t * (think ? 2.2 : 1)
      const bright = (s === 'trouble' ? 0.35 : 1) * (reduce ? 0.5 + level : 1)
      ctx.clearRect(0, 0, w, h)
      const envelope = (x: number) => Math.exp(-((x - w / 2) ** 2) / (2 * sigma * sigma))
      ctx.globalCompositeOperation = 'lighter'
      for (const k of HARMONICS) {
        const color = think && k.warm ? SKY : k.color
        ctx.beginPath()
        ctx.moveTo(0, mid)
        for (let x = 0; x <= w; x += 3) {
          const y = envelope(x) * amp * k.a * Math.sin((2 * Math.PI * k.f * x) / w + k.v * tt)
          ctx.lineTo(x, mid - Math.abs(y))
        }
        for (let x = w; x >= 0; x -= 3) {
          const y =
            envelope(x) * amp * k.a * 0.35 * Math.sin((2 * Math.PI * k.f * x) / w + k.v * tt + 1.3)
          ctx.lineTo(x, mid + Math.abs(y))
        }
        ctx.closePath()
        const fill = ctx.createLinearGradient(0, mid - amp, 0, mid + amp * 0.4)
        fill.addColorStop(0, `rgba(${color},${k.alpha * bright})`)
        fill.addColorStop(1, `rgba(${color},0)`)
        ctx.fillStyle = fill
        ctx.fill()
      }
      ctx.globalCompositeOperation = 'source-over'
    }
    frame = requestAnimationFrame(draw)
    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
    }
  }, [])

  return (
    <button type="button" className={`wave wave-${state}`} onClick={onPress} aria-label={label}>
      <canvas ref={canvas} className="wave-canvas" />
    </button>
  )
}
