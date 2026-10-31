import { useEffect, useRef, useState } from 'react'
import { Animated, Easing, Pressable, StyleSheet, Text } from 'react-native'
import { vh } from './palette'

/** How long an approval is held (docs/product/voice-home-design.md): long enough that a slip
 * of the finger does nothing, short enough not to feel like a wait. */
export const HOLD_MS = 600

/** A button that acts only when held for HOLD_MS (600 ms). Letting go early or a quick tap
 * does nothing. A spoken yes never presses it; it only lights it (`lit`). */
export function HoldButton({
  label,
  disabled = false,
  lit = false,
  onHeld,
}: {
  label: string
  disabled?: boolean
  lit?: boolean
  onHeld: () => void
}) {
  const [holding, setHolding] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const fill = useRef(new Animated.Value(0)).current

  const stop = () => {
    if (timer.current) {
      clearTimeout(timer.current)
      timer.current = null
    }
    fill.stopAnimation()
    fill.setValue(0)
    setHolding(false)
  }

  const start = () => {
    if (disabled || holding) return
    setHolding(true)
    fill.setValue(0)
    Animated.timing(fill, {
      toValue: 1,
      duration: HOLD_MS,
      easing: Easing.linear,
      useNativeDriver: true,
    }).start()
    timer.current = setTimeout(() => {
      timer.current = null
      fill.setValue(0)
      setHolding(false)
      onHeld()
    }, HOLD_MS)
  }

  useEffect(() => {
    return () => {
      if (timer.current) clearTimeout(timer.current)
    }
  }, [])

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${label} (hold)`}
      accessibilityState={{ disabled, selected: lit }}
      disabled={disabled}
      onPressIn={start}
      onPressOut={stop}
      style={[
        styles.button,
        lit ? styles.lit : null,
        holding ? styles.holding : null,
        disabled ? styles.disabled : null,
      ]}
    >
      <Animated.View
        pointerEvents="none"
        style={[
          styles.fill,
          {
            opacity: holding ? 1 : 0,
            transform: [{ scaleX: fill }],
          },
        ]}
      />
      <Text style={[styles.label, holding ? styles.labelHolding : null]}>
        {holding ? 'Keep holding' : label}
      </Text>
    </Pressable>
  )
}

const styles = StyleSheet.create({
  button: {
    flex: 1,
    minHeight: 56,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: vh.gold,
    backgroundColor: 'transparent',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
    paddingHorizontal: 20,
  },
  lit: {
    backgroundColor: vh.goldSoft,
    borderWidth: 2,
  },
  holding: {
    borderColor: vh.gold,
  },
  disabled: {
    opacity: 0.5,
  },
  fill: {
    position: 'absolute',
    top: 0,
    bottom: 0,
    left: 0,
    right: 0,
    backgroundColor: vh.gold,
  },
  label: {
    color: vh.warmText,
    fontSize: 16,
    fontWeight: '600',
  },
  labelHolding: {
    color: vh.ink,
  },
})
