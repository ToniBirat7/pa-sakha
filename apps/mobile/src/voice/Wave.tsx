import { type NativeModule, requireNativeView, requireOptionalNativeModule } from 'expo'
import {
  type ComponentType,
  type Ref,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
} from 'react'
import {
  AccessibilityInfo,
  Animated,
  Easing,
  Pressable,
  type StyleProp,
  StyleSheet,
  View,
  type ViewStyle,
} from 'react-native'

export type LightState = 'resting' | 'listening' | 'thinking' | 'speaking' | 'choosing' | 'trouble'

export type WaveMode = 'native' | 'animated' | 'none'

export type WaveHandle = {
  /** The input level, 0 to 1, sent at most 30 times a second with zero React re-renders. */
  level: (value: number) => void
  /** One syllable or word beat while Sakha speaks. */
  beat: () => void
}

type QuickCaptureWaveModule = NativeModule & {
  setWaveLevel?: (level: number) => void
  pulseWave?: () => void
  waveMode?: () => string
  sustainListen?: () => boolean
}

type NativeWaveProps = {
  state: string
  reduceMotion: boolean
  style?: StyleProp<ViewStyle>
}

const nativeModule = requireOptionalNativeModule<QuickCaptureWaveModule>('QuickCapture')

const NativeWaveCanvas: ComponentType<NativeWaveProps> | null = nativeModule
  ? requireNativeView<NativeWaveProps>('QuickCapture')
  : null

/** Minimum interval between JS-to-native level updates (34 ms = 29.4 Hz, <= 30 Hz cap). */
export const MIN_LEVEL_INTERVAL_MS = 34

/** Returns the active wave mode from the Android launch intent (`native`, `animated`, or `none`). */
export function currentWaveMode(): WaveMode {
  try {
    const raw = nativeModule?.waveMode?.()
    if (raw === 'animated' || raw === 'none' || raw === 'native') return raw
  } catch {
    // Fall back to default mode when native module is absent.
  }
  return NativeWaveCanvas ? 'native' : 'animated'
}

/** Whether the current launch intent requested sustained 30s listening for gfxinfo benchmarking. */
export function isSustainedListen(): boolean {
  try {
    return Boolean(nativeModule?.sustainListen?.())
  } catch {
    return false
  }
}

const BAR_COUNT = 24
const HARMONIC_COLORS = ['#fbbf24', '#60a5fa', '#34d399', '#a78bfa'] as const

const BARS = Array.from({ length: BAR_COUNT }, (_, idx) => {
  const norm = (idx / (BAR_COUNT - 1)) * 2 - 1
  const env = Math.exp(-3.5 * norm * norm)
  const h0 = Math.abs(Math.sin(norm * Math.PI * 1.1 + 0.2))
  const h1 = Math.abs(Math.sin(norm * Math.PI * 1.9 + 1.1))
  const h2 = Math.abs(Math.sin(norm * Math.PI * 2.7 + 2.3))
  const h3 = Math.abs(Math.sin(norm * Math.PI * 3.5 + 0.7))
  return {
    idx,
    env,
    h0,
    h1,
    h2,
    h3,
    color: HARMONIC_COLORS[idx % HARMONIC_COLORS.length] ?? '#fbbf24',
  }
})

/**
 * Plain React Native `Animated` four-harmonic wave baseline (Report 37 section 2.2, A24).
 * Uses `useNativeDriver: true` across 24 Gaussian-windowed bars weighted by 4 harmonic oscillators.
 */
export function AnimatedWave({
  state,
  reduceMotion,
  ref,
}: {
  state: LightState
  reduceMotion: boolean
  ref?: Ref<WaveHandle> | undefined
}) {
  const levelVal = useRef(new Animated.Value(0)).current
  const beatVal = useRef(new Animated.Value(0)).current
  const osc0 = useRef(new Animated.Value(0)).current
  const osc1 = useRef(new Animated.Value(0)).current
  const osc2 = useRef(new Animated.Value(0)).current
  const osc3 = useRef(new Animated.Value(0)).current
  const lastSentRef = useRef(0)

  useImperativeHandle(ref, () => ({
    level: (value: number) => {
      const now = Date.now()
      if (now - lastSentRef.current < MIN_LEVEL_INTERVAL_MS && value > 0) return
      lastSentRef.current = now
      const clamped = Math.max(0, Math.min(1, value))
      levelVal.setValue(clamped)
    },
    beat: () => {
      if (reduceMotion) return
      beatVal.setValue(1)
      Animated.timing(beatVal, {
        toValue: 0,
        duration: 240,
        easing: Easing.out(Easing.cubic),
        useNativeDriver: true,
      }).start()
    },
  }))

  useEffect(() => {
    osc0.stopAnimation()
    osc1.stopAnimation()
    osc2.stopAnimation()
    osc3.stopAnimation()
    osc0.setValue(0)
    osc1.setValue(0)
    osc2.setValue(0)
    osc3.setValue(0)
    if (state !== 'listening') levelVal.setValue(0)
    if (reduceMotion) return

    const makeLoop = (val: Animated.Value, duration: number) =>
      Animated.loop(
        Animated.sequence([
          Animated.timing(val, {
            toValue: 1,
            duration,
            easing: Easing.inOut(Easing.sin),
            useNativeDriver: true,
          }),
          Animated.timing(val, {
            toValue: 0,
            duration,
            easing: Easing.inOut(Easing.sin),
            useNativeDriver: true,
          }),
        ]),
      )

    const factor = state === 'resting' ? 2.2 : state === 'thinking' ? 0.85 : 1.0
    const loops = [
      makeLoop(osc0, Math.round(780 * factor)),
      makeLoop(osc1, Math.round(520 * factor)),
      makeLoop(osc2, Math.round(370 * factor)),
      makeLoop(osc3, Math.round(280 * factor)),
    ]
    for (const l of loops) l.start()
    return () => {
      for (const l of loops) l.stop()
    }
  }, [levelVal, osc0, osc1, osc2, osc3, reduceMotion, state])

  const barNodes = useMemo(
    () =>
      BARS.map((b) => {
        const baseScale =
          state === 'resting'
            ? 0.08
            : state === 'thinking' || state === 'choosing'
              ? 0.22
              : state === 'trouble'
                ? 0.06
                : 0.14
        const oscMix = Animated.add(
          Animated.multiply(osc0, 0.35 * b.h0),
          Animated.add(
            Animated.multiply(osc1, 0.28 * b.h1),
            Animated.add(
              Animated.multiply(osc2, 0.22 * b.h2),
              Animated.multiply(osc3, 0.15 * b.h3),
            ),
          ),
        )
        const activeSignal =
          state === 'speaking'
            ? Animated.add(0.18, Animated.multiply(beatVal, 0.7))
            : state === 'listening'
              ? Animated.add(0.12, Animated.multiply(levelVal, 0.88))
              : new Animated.Value(baseScale)
        const scaleY = reduceMotion
          ? 0.03
          : Animated.add(
              0.04,
              Animated.multiply(b.env, Animated.multiply(activeSignal, Animated.add(0.35, oscMix))),
            )
        return {
          idx: b.idx,
          color: state === 'trouble' ? '#f87171' : b.color,
          scaleY,
          opacity:
            state === 'trouble'
              ? 0.55
              : reduceMotion
                ? levelVal.interpolate({ inputRange: [0, 1], outputRange: [0.35, 1] })
                : 0.45 + 0.5 * b.env,
        }
      }),
    [beatVal, levelVal, osc0, osc1, osc2, osc3, reduceMotion, state],
  )

  return (
    <View pointerEvents="none" testID="wave-animated" style={styles.animatedRow}>
      {barNodes.map((b) => (
        <Animated.View
          key={b.idx}
          style={[
            styles.bar,
            {
              backgroundColor: b.color,
              opacity: b.opacity,
              transform: [{ scaleY: b.scaleY }],
            },
          ]}
        />
      ))}
    </View>
  )
}

/**
 * Hardware-accelerated native `SakhaWaveView` wrapper (`android.graphics.Canvas` + `Choreographer`,
 * Report 37 section 2.2, A24). Updates input level across the module bridge at most 30 times/s
 * with zero React re-renders.
 */
export function NativeWave({
  state,
  reduceMotion,
  ref,
}: {
  state: LightState
  reduceMotion: boolean
  ref?: Ref<WaveHandle> | undefined
}) {
  const lastSentRef = useRef(0)

  useImperativeHandle(ref, () => ({
    level: (value: number) => {
      const now = Date.now()
      if (now - lastSentRef.current < MIN_LEVEL_INTERVAL_MS && value > 0) return
      lastSentRef.current = now
      const clamped = Math.max(0, Math.min(1, value))
      nativeModule?.setWaveLevel?.(clamped)
    },
    beat: () => {
      if (reduceMotion) return
      nativeModule?.pulseWave?.()
    },
  }))

  useEffect(() => {
    if (state !== 'listening') {
      nativeModule?.setWaveLevel?.(0)
    }
  }, [state])

  if (!NativeWaveCanvas) {
    return <AnimatedWave ref={ref} state={state} reduceMotion={reduceMotion} />
  }

  return <NativeWaveCanvas state={state} reduceMotion={reduceMotion} style={styles.waveCanvas} />
}

/**
 * Sakha's four-harmonic voice wave (Report 37, A24): renders the native `SakhaWaveView` on Android,
 * or `AnimatedWave` when `mode="animated"` or in Jest, or an empty container when `mode="none"`.
 */
export function Wave({
  state,
  label,
  onPress,
  mode,
  ref,
}: {
  state: LightState
  label: string
  onPress: () => void
  mode?: WaveMode | undefined
  ref?: Ref<WaveHandle> | undefined
}) {
  const [reduceMotion, setReduceMotion] = useState(false)
  const resolvedMode = mode ?? currentWaveMode()

  useEffect(() => {
    let active = true
    AccessibilityInfo.isReduceMotionEnabled?.()
      .then((enabled) => {
        if (active) setReduceMotion(Boolean(enabled))
      })
      .catch(() => {})
    const sub = AccessibilityInfo.addEventListener?.('reduceMotionChanged', (enabled) => {
      if (active) setReduceMotion(Boolean(enabled))
    })
    return () => {
      active = false
      sub?.remove?.()
    }
  }, [])

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      style={styles.button}
    >
      {resolvedMode === 'none' ? (
        <View pointerEvents="none" testID="wave-none" style={styles.waveCanvas} />
      ) : resolvedMode === 'native' && NativeWaveCanvas ? (
        <NativeWave ref={ref} state={state} reduceMotion={reduceMotion} />
      ) : (
        <AnimatedWave ref={ref} state={state} reduceMotion={reduceMotion} />
      )}
    </Pressable>
  )
}

const styles = StyleSheet.create({
  button: {
    width: 220,
    height: 148,
    borderRadius: 74,
    alignItems: 'center',
    justifyContent: 'center',
  },
  waveCanvas: {
    width: 220,
    height: 132,
  },
  animatedRow: {
    width: 204,
    height: 120,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 6,
  },
  bar: {
    width: 4,
    height: 96,
    borderRadius: 2,
  },
})
