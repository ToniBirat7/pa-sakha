import { defaultPalette, palettes, wave as waveColors } from '@pa-sakha/ui/tokens'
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
  Text,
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

const NativeWaveCanvas: ComponentType<NativeWaveProps> | null = (() => {
  try {
    return requireNativeView<NativeWaveProps>('QuickCapture')
  } catch {
    return null
  }
})()

/** Minimum interval between JS-to-native level updates (34 ms = 29.4 Hz, <= 30 Hz cap). */
export const MIN_LEVEL_INTERVAL_MS = 34

// The wave's ground in both themes: the default palette's night, so its marigold, rose and sky
// read on it (on a light surface they washed out to nothing, report 48 D1).
const night = palettes[defaultPalette].dark
export const INK = night.bg
const CAPTION = night.textMuted

/**
 * Sakha's four-harmonic listening wave (Report 37, A24, A26, docs/product/design-system.md):
 * renders the continuous sinusoidal harmonic curve via the hardware-accelerated Kotlin view
 * with zero per-frame React re-renders and sub-15 MB memory footprint, in a dark capsule that
 * is the one thing to tap. `caption` is the word drawn inside it for what a tap does ("Send",
 * "Stop"), and `onLongPress` what a hold does. Without the native view (Expo Go, an older dev
 * client) a visible line stands in, so the target is never an empty space.
 */
export function Wave({
  state,
  label,
  caption,
  onPress,
  onLongPress,
  ref,
  style,
  canvasStyle,
}: {
  state: LightState
  label: string
  caption?: string | undefined
  onPress: () => void
  onLongPress?: (() => void) | undefined
  ref?: Ref<WaveHandle> | undefined
  style?: StyleProp<ViewStyle>
  canvasStyle?: StyleProp<ViewStyle>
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
      onLongPress={onLongPress}
      style={[styles.button, style]}
    >
      {NativeWaveCanvas ? (
        <NativeWaveCanvas
          testID="wave-canvas"
          state={state}
          reduceMotion={reduceMotion}
          style={[styles.waveCanvas, canvasStyle]}
        />
      ) : (
        <View pointerEvents="none" testID="wave-canvas" style={[styles.waveCanvas, canvasStyle]}>
          <View
            testID="wave-line"
            style={[
              styles.line,
              { backgroundColor: state === 'trouble' ? night.danger : waveColors.marigold },
            ]}
          />
        </View>
      )}
      {caption ? (
        <View pointerEvents="none" style={styles.captionBox}>
          <Text testID="wave-caption" style={styles.caption}>
            {caption}
          </Text>
        </View>
      ) : null}
    </Pressable>
  )
}

const styles = StyleSheet.create({
  button: {
    backgroundColor: INK,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  waveCanvas: {
    width: '100%',
    height: '100%',
    justifyContent: 'center',
  },
  line: {
    marginHorizontal: 16,
    height: 3,
    borderRadius: 2,
    opacity: 0.85,
  },
  captionBox: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    alignItems: 'center',
    justifyContent: 'center',
  },
  caption: {
    color: CAPTION,
    fontSize: 11,
    fontWeight: '600',
    letterSpacing: 1.2,
    textTransform: 'uppercase',
  },
})
