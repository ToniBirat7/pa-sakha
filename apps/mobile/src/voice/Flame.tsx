import { type Ref, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { AccessibilityInfo, Animated, Easing, Pressable, StyleSheet, View } from 'react-native'
import { vh } from './palette'

export type LightState = 'resting' | 'listening' | 'thinking' | 'speaking' | 'choosing' | 'trouble'

export type FlameHandle = {
  /** The input level, 0 to 1, written straight to the native animated node: no React render. */
  level: (value: number) => void
  /** One beat, on each sentence or word Sakha says. */
  beat: () => void
}

/** Sakha's light, a lamp's flame in a clay diyo (docs/product/voice-home-design.md): it breathes
 * at rest, grows with the voice it hears, sways while thinking and beats as Sakha speaks.
 * Driven by React Native Animated values on the native UI thread with zero React re-renders. */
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
  const levelVal = useRef(new Animated.Value(0)).current
  const breatheVal = useRef(new Animated.Value(0)).current
  const swayVal = useRef(new Animated.Value(0)).current
  const beatVal = useRef(new Animated.Value(0)).current
  const rippleVal = useRef(new Animated.Value(0)).current
  const [reduceMotion, setReduceMotion] = useState(false)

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
      const clamped = Math.max(0, Math.min(1, value))
      levelVal.setValue(clamped)
    },
    beat: () => {
      if (reduceMotion) return
      beatVal.setValue(1)
      Animated.timing(beatVal, {
        toValue: 0,
        duration: 260,
        easing: Easing.out(Easing.cubic),
        useNativeDriver: true,
      }).start()
    },
  }))

  useEffect(() => {
    breatheVal.stopAnimation()
    swayVal.stopAnimation()
    rippleVal.stopAnimation()
    breatheVal.setValue(0)
    swayVal.setValue(0)
    rippleVal.setValue(0)
    if (state !== 'listening') levelVal.setValue(0)
    if (reduceMotion) return

    let loop: Animated.CompositeAnimation | null = null
    if (state === 'resting') {
      loop = Animated.loop(
        Animated.sequence([
          Animated.timing(breatheVal, {
            toValue: 1,
            duration: 2000,
            easing: Easing.inOut(Easing.sin),
            useNativeDriver: true,
          }),
          Animated.timing(breatheVal, {
            toValue: 0,
            duration: 2000,
            easing: Easing.inOut(Easing.sin),
            useNativeDriver: true,
          }),
        ]),
      )
    } else if (state === 'listening') {
      loop = Animated.loop(
        Animated.timing(rippleVal, {
          toValue: 1,
          duration: 1800,
          easing: Easing.out(Easing.quad),
          useNativeDriver: true,
        }),
      )
    } else if (state === 'thinking') {
      loop = Animated.loop(
        Animated.sequence([
          Animated.timing(swayVal, {
            toValue: 1,
            duration: 900,
            easing: Easing.inOut(Easing.sin),
            useNativeDriver: true,
          }),
          Animated.timing(swayVal, {
            toValue: -1,
            duration: 900,
            easing: Easing.inOut(Easing.sin),
            useNativeDriver: true,
          }),
        ]),
      )
    }
    loop?.start()
    return () => loop?.stop()
  }, [breatheVal, levelVal, reduceMotion, rippleVal, state, swayVal])

  const haloScale = levelVal.interpolate({
    inputRange: [0, 1],
    outputRange: [0.9, 1.25],
  })
  const haloOpacity =
    state === 'trouble'
      ? 0.2
      : levelVal.interpolate({
          inputRange: [0, 1],
          outputRange: [0.45, 1],
        })

  const bodyScale =
    state === 'resting' && !reduceMotion
      ? breatheVal.interpolate({ inputRange: [0, 1], outputRange: [0.86, 0.96] })
      : state === 'speaking' && !reduceMotion
        ? beatVal.interpolate({ inputRange: [0, 1], outputRange: [0.95, 1.1] })
        : levelVal.interpolate({ inputRange: [0, 1], outputRange: [0.9, 1.45] })

  const bodyRotate = swayVal.interpolate({
    inputRange: [-1, 1],
    outputRange: ['-4deg', '4deg'],
  })

  const ringScale =
    state === 'listening' && !reduceMotion
      ? rippleVal.interpolate({ inputRange: [0, 1], outputRange: [0.9, 1.5] })
      : 1
  const ringOpacity =
    state === 'listening' && !reduceMotion
      ? rippleVal.interpolate({ inputRange: [0, 1], outputRange: [0.9, 0] })
      : state === 'thinking' || state === 'choosing'
        ? 0.65
        : 0

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      style={styles.button}
    >
      <Animated.View
        pointerEvents="none"
        style={[
          styles.haloWrap,
          {
            opacity: haloOpacity,
            transform: [{ scale: reduceMotion ? 1 : haloScale }],
          },
        ]}
      >
        <View style={styles.haloOuter} />
        <View style={styles.haloMid} />
        <View style={styles.haloInner} />
      </Animated.View>
      <Animated.View
        pointerEvents="none"
        style={[
          styles.ring,
          state === 'thinking' ? styles.ringThinking : null,
          {
            opacity: ringOpacity,
            transform: [{ scale: ringScale }],
          },
        ]}
      />
      <Animated.View
        pointerEvents="none"
        style={[
          styles.body,
          state === 'trouble' ? styles.bodyTrouble : null,
          {
            transform: [
              { translateY: -6 },
              { scale: reduceMotion ? 0.92 : bodyScale },
              { rotate: reduceMotion ? '0deg' : bodyRotate },
            ],
          },
        ]}
      >
        <View style={styles.outer} />
        <View style={styles.inner} />
        <View style={styles.core} />
      </Animated.View>
      <View pointerEvents="none" style={styles.diyo} />
    </Pressable>
  )
}

const styles = StyleSheet.create({
  button: {
    width: 168,
    height: 168,
    borderRadius: 84,
    alignItems: 'center',
    justifyContent: 'center',
  },
  haloWrap: {
    position: 'absolute',
    width: 156,
    height: 156,
    alignItems: 'center',
    justifyContent: 'center',
  },
  haloOuter: {
    position: 'absolute',
    width: 156,
    height: 156,
    borderRadius: 78,
    backgroundColor: 'rgba(255, 160, 60, 0.045)',
  },
  haloMid: {
    position: 'absolute',
    width: 120,
    height: 120,
    borderRadius: 60,
    backgroundColor: 'rgba(255, 165, 65, 0.065)',
  },
  haloInner: {
    position: 'absolute',
    width: 88,
    height: 88,
    borderRadius: 44,
    backgroundColor: 'rgba(255, 175, 75, 0.1)',
  },
  ring: {
    position: 'absolute',
    width: 108,
    height: 108,
    borderRadius: 54,
    borderWidth: 1.5,
    borderColor: 'rgba(255, 196, 130, 0.35)',
  },
  ringThinking: {
    borderColor: 'rgba(255, 196, 130, 0.6)',
  },
  body: {
    width: 64,
    height: 92,
    alignItems: 'center',
    justifyContent: 'flex-end',
  },
  bodyTrouble: {
    opacity: 0.55,
  },
  outer: {
    position: 'absolute',
    bottom: 2,
    width: 58,
    height: 58,
    borderTopLeftRadius: 29,
    borderBottomLeftRadius: 29,
    borderBottomRightRadius: 29,
    borderTopRightRadius: 4,
    backgroundColor: vh.ember,
    transform: [{ rotate: '-45deg' }],
  },
  inner: {
    position: 'absolute',
    bottom: 6,
    width: 36,
    height: 36,
    borderTopLeftRadius: 18,
    borderBottomLeftRadius: 18,
    borderBottomRightRadius: 18,
    borderTopRightRadius: 3,
    backgroundColor: vh.gold,
    transform: [{ rotate: '-45deg' }],
  },
  core: {
    position: 'absolute',
    bottom: 9,
    width: 16,
    height: 16,
    borderTopLeftRadius: 8,
    borderBottomLeftRadius: 8,
    borderBottomRightRadius: 8,
    borderTopRightRadius: 2,
    backgroundColor: vh.core,
    transform: [{ rotate: '-45deg' }],
  },
  diyo: {
    position: 'absolute',
    bottom: 31,
    width: 70,
    height: 20,
    borderTopLeftRadius: 6,
    borderTopRightRadius: 6,
    borderBottomLeftRadius: 34,
    borderBottomRightRadius: 34,
    backgroundColor: vh.diyoClay,
    borderTopWidth: 2,
    borderTopColor: vh.diyoRim,
  },
})
