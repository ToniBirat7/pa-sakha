import { motion } from '@pa-sakha/ui/tokens'
import { type ReactNode, useEffect, useMemo, useRef, useSyncExternalStore } from 'react'
import { AccessibilityInfo, Animated, Easing, StyleSheet } from 'react-native'
import Svg, { Defs, LinearGradient, RadialGradient, Rect, Stop } from 'react-native-svg'
import { useTheme } from './theme'

// The page's ground as on the web (A-94): the palette's two glows over its background, one from
// the top right and one from the bottom left, drawn once behind every screen.
export function Backdrop() {
  const { color } = useTheme()
  return (
    <Svg style={StyleSheet.absoluteFill} pointerEvents="none" accessibilityElementsHidden>
      <Defs>
        <RadialGradient id="glowA" cx="100%" cy="0%" r="80%">
          <Stop offset="0" stopColor={color.glowA} />
          <Stop offset="1" stopColor={color.glowA} stopOpacity={0} />
        </RadialGradient>
        <RadialGradient id="glowB" cx="0%" cy="100%" r="75%">
          <Stop offset="0" stopColor={color.glowB} />
          <Stop offset="1" stopColor={color.glowB} stopOpacity={0} />
        </RadialGradient>
      </Defs>
      <Rect width="100%" height="100%" fill={color.bg} />
      <Rect width="100%" height="100%" fill="url(#glowA)" />
      <Rect width="100%" height="100%" fill="url(#glowB)" />
    </Svg>
  )
}

// The primary fill: the accent running into its gradient end, as `.ps-button-primary` does.
export function AccentFill({ radius }: { radius: number }) {
  const { color } = useTheme()
  return (
    <Svg style={StyleSheet.absoluteFill} pointerEvents="none" accessibilityElementsHidden>
      <Defs>
        <LinearGradient id="fill" x1="0" y1="0" x2="1" y2="1">
          <Stop offset="0" stopColor={color.accentFill} />
          <Stop offset="1" stopColor={color.accentFillEnd} />
        </LinearGradient>
      </Defs>
      <Rect width="100%" height="100%" rx={radius} ry={radius} fill="url(#fill)" />
    </Svg>
  )
}

const EASE = Easing.bezier(0.22, 1, 0.36, 1)

// Under the system's reduce-motion setting nothing moves; everything is shown at rest. One
// setting for the whole app, asked once: each message asking for itself added a listener and
// a native call per row.
let stillNow = false
const stillWatchers = new Set<() => void>()
let stillAsked = false
function watchStill(changed: () => void): () => void {
  stillWatchers.add(changed)
  if (!stillAsked) {
    stillAsked = true
    const set = (still: boolean) => {
      stillNow = still
      for (const watcher of stillWatchers) watcher()
    }
    void AccessibilityInfo.isReduceMotionEnabled().then(set)
    AccessibilityInfo.addEventListener('reduceMotionChanged', set)
  }
  return () => stillWatchers.delete(changed)
}

function useStill(): boolean {
  return useSyncExternalStore(watchStill, () => stillNow)
}

// The Live button breathes, a slow ring in its own colours, as `.chat-live::after` does.
export function Breathing({ size }: { size: number }) {
  const { color } = useTheme()
  const still = useStill()
  const t = useRef(new Animated.Value(0)).current
  useEffect(() => {
    if (still) return
    const loop = Animated.loop(
      Animated.timing(t, { toValue: 1, duration: 2800, easing: EASE, useNativeDriver: true }),
    )
    loop.start()
    return () => loop.stop()
  }, [still, t])
  // Made once: new interpolations each render re-attached the native animation nodes.
  const style = useMemo(
    () => ({
      position: 'absolute' as const,
      width: size + 6,
      height: size + 6,
      borderRadius: (size + 6) / 2,
      borderWidth: 2,
      borderColor: color.accentFillEnd,
      opacity: t.interpolate({ inputRange: [0, 0.7, 1], outputRange: [0.55, 0, 0] }),
      transform: [
        { scale: t.interpolate({ inputRange: [0, 0.7, 1], outputRange: [0.92, 1.35, 1.35] }) },
      ],
    }),
    [size, color.accentFillEnd, t],
  )
  if (still) return null
  return <Animated.View pointerEvents="none" style={style} />
}

// Things arrive: a message or card rises a few pixels as it fades in, from a visible start.
export function Rise({ children }: { children: ReactNode }) {
  const still = useStill()
  const t = useRef(new Animated.Value(0)).current
  useEffect(() => {
    Animated.timing(t, {
      toValue: 1,
      duration: motion.base,
      easing: EASE,
      useNativeDriver: true,
    }).start()
  }, [t])
  const style = useMemo(
    () => ({
      opacity: t.interpolate({ inputRange: [0, 1], outputRange: [0.4, 1] }),
      transform: [{ translateY: t.interpolate({ inputRange: [0, 1], outputRange: [6, 0] }) }],
    }),
    [t],
  )
  if (still) return <>{children}</>
  return <Animated.View style={style}>{children}</Animated.View>
}
