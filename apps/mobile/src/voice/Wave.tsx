import { type NativeModule, requireNativeView, requireOptionalNativeModule } from 'expo'
import {
  type ComponentType,
  type Ref,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from 'react'
import {
  AccessibilityInfo,
  Pressable,
  type StyleProp,
  StyleSheet,
  UIManager,
  View,
  type ViewStyle,
} from 'react-native'

export type LightState = 'resting' | 'listening' | 'thinking' | 'speaking' | 'choosing' | 'trouble'

export type WaveHandle = {
  /** The input level, 0 to 1, sent at most 30 times a second with zero React re-renders. */
  level: (value: number) => void
  /** One syllable or word beat while Sakha speaks. */
  beat: () => void
}

type QuickCaptureWaveModule = NativeModule & {
  setWaveLevel?: (level: number) => void
  pulseWave?: () => void
}

type NativeWaveProps = {
  state: string
  reduceMotion: boolean
  style?: StyleProp<ViewStyle>
  testID?: string
}

const nativeModule = requireOptionalNativeModule<QuickCaptureWaveModule>('QuickCapture')

const hasViewManager = Boolean(
  nativeModule &&
    typeof UIManager?.getViewManagerConfig === 'function' &&
    (UIManager.getViewManagerConfig('ViewManagerAdapter_QuickCapture') ||
      UIManager.getViewManagerConfig('QuickCapture')),
)

const NativeWaveCanvas: ComponentType<NativeWaveProps> | null = hasViewManager
  ? requireNativeView<NativeWaveProps>('QuickCapture')
  : null

/** Minimum interval between JS-to-native level updates (34 ms = 29.4 Hz, <= 30 Hz cap). */
export const MIN_LEVEL_INTERVAL_MS = 34

/**
 * Sakha's four-harmonic listening wave (Report 37, A24, A26, docs/product/design-system.md):
 * renders the continuous sinusoidal harmonic curve via the hardware-accelerated Kotlin view
 * with zero per-frame React re-renders and sub-15 MB memory footprint.
 */
export function Wave({
  state,
  label,
  onPress,
  ref,
}: {
  state: LightState
  label: string
  onPress: () => void
  ref?: Ref<WaveHandle> | undefined
}) {
  const [reduceMotion, setReduceMotion] = useState(false)
  const lastSentRef = useRef(0)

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

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      style={styles.button}
    >
      {NativeWaveCanvas ? (
        <NativeWaveCanvas
          testID="wave-canvas"
          state={state}
          reduceMotion={reduceMotion}
          style={styles.waveCanvas}
        />
      ) : (
        <View pointerEvents="none" testID="wave-canvas" style={styles.waveCanvas} />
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
})
