import { defaultPalette, palettes, wave as waveColors } from '@pa-sakha/ui/tokens'
import { type NativeModule, requireNativeView, requireOptionalNativeModule } from 'expo'
import {
  type ComponentType,
  type ReactNode,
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
import { Icon, type IconName } from '../Icon'

export type LightState = 'resting' | 'listening' | 'thinking' | 'speaking' | 'choosing' | 'trouble'

export type WaveHandle = {
  /** The input level, 0 to 1, sent at most 30 times a second with zero React re-renders. */
  level: (value: number) => void
  /** One syllable or word beat while Sakha speaks. */
  beat: () => void
}

/** The one thing a tap does now, shown as a labelled button under the wave. */
export type VoiceAction = {
  label: string
  icon: IconName
  onPress: () => void
  onLongPress?: (() => void) | undefined
  /** Marigold, for the action that starts or resumes talking. */
  strong?: boolean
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

// The dock's ground in both themes: the default palette's night, so the wave's light adds up
// on it (on a light surface it washed out to nothing, report 48 D1).
const night = palettes[defaultPalette].dark
export const INK = night.bg
const TEXT = night.text
const MUTED = night.textMuted
const QUIET_FILL = 'rgba(255,255,255,0.10)'
const QUIET_BORDER = 'rgba(255,255,255,0.14)'

/**
 * Sakha's voice dock (the founder, 2026-11-07: the old strip was confusing and its wave
 * spiky): a dark panel with the fluid wave across it (the native `SakhaWaveView`, no React
 * render per frame), a line saying what is happening, and two labelled buttons: the one
 * thing a tap does now (`action`, none while Sakha works) and End. A tap on the wave does
 * the same as the action button, for whoever learned to tap the wave. Without the native
 * view (Expo Go, an older dev client) a still line stands in.
 */
export function VoiceDock({
  state,
  status,
  statusTestID,
  action,
  endLabel,
  onEnd,
  label,
  ref,
  children,
}: {
  state: LightState
  status: string
  statusTestID: string
  action: VoiceAction | null
  endLabel: string
  onEnd: () => void
  label: string
  ref?: Ref<WaveHandle> | undefined
  /** Drawn over the wave, as the Live pill's quiet bar. */
  children?: ReactNode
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
    if (state !== 'listening' && state !== 'speaking') {
      nativeModule?.setWaveLevel?.(0)
    }
  }, [state])

  return (
    <View accessibilityLabel={label} style={styles.dock}>
      <Pressable
        accessible={false}
        onPress={action?.onPress}
        onLongPress={action?.onLongPress}
        style={styles.waveArea}
      >
        {NativeWaveCanvas ? (
          <NativeWaveCanvas
            testID="wave-canvas"
            state={state}
            reduceMotion={reduceMotion}
            style={styles.canvas}
          />
        ) : (
          <View pointerEvents="none" testID="wave-canvas" style={styles.canvas}>
            <View
              testID="wave-line"
              style={[
                styles.line,
                { backgroundColor: state === 'trouble' ? night.danger : waveColors.marigold },
              ]}
            />
          </View>
        )}
        {children}
      </Pressable>
      <Text
        testID={statusTestID}
        accessibilityLiveRegion="polite"
        numberOfLines={2}
        style={styles.status}
      >
        {status}
      </Text>
      <View style={styles.row}>
        {action ? (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={action.label}
            onPress={action.onPress}
            onLongPress={action.onLongPress}
            style={({ pressed }) => [
              styles.button,
              styles.action,
              action.strong ? styles.strong : styles.quiet,
              pressed && styles.pressed,
            ]}
          >
            <Icon name={action.icon} size={20} color={action.strong ? INK : TEXT} />
            <Text style={[styles.buttonText, { color: action.strong ? INK : TEXT }]}>
              {action.label}
            </Text>
          </Pressable>
        ) : (
          <View style={styles.action} />
        )}
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={endLabel}
          onPress={onEnd}
          style={({ pressed }) => [styles.button, styles.end, pressed && styles.pressed]}
        >
          <Icon name="x" size={18} color={MUTED} />
          <Text style={[styles.buttonText, { color: MUTED }]}>End</Text>
        </Pressable>
      </View>
    </View>
  )
}

const styles = StyleSheet.create({
  dock: {
    backgroundColor: INK,
    borderRadius: 28,
    paddingHorizontal: 14,
    paddingTop: 6,
    paddingBottom: 14,
    gap: 8,
    elevation: 8,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.22,
    shadowRadius: 10,
  },
  waveArea: {
    height: 88,
    justifyContent: 'center',
  },
  canvas: {
    width: '100%',
    height: '100%',
    justifyContent: 'center',
  },
  line: {
    marginHorizontal: 24,
    height: 3,
    borderRadius: 2,
    opacity: 0.85,
  },
  status: {
    color: TEXT,
    fontSize: 15,
    lineHeight: 22,
    minHeight: 44,
    textAlign: 'center',
    paddingHorizontal: 8,
  },
  row: {
    flexDirection: 'row',
    gap: 10,
  },
  button: {
    height: 48,
    borderRadius: 999,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    paddingHorizontal: 18,
  },
  action: {
    flex: 1,
  },
  strong: {
    backgroundColor: waveColors.marigold,
  },
  quiet: {
    backgroundColor: QUIET_FILL,
  },
  end: {
    borderWidth: 1,
    borderColor: QUIET_BORDER,
  },
  pressed: {
    opacity: 0.7,
  },
  buttonText: {
    fontSize: 15,
    fontWeight: '600',
  },
})
