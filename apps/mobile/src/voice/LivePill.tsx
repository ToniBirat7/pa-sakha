import type { DeviceFile } from '@pa-sakha/ts-core'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Pressable, StyleSheet, Text, View } from 'react-native'
import { useTheme } from '../theme'
import { type Clip, type Recording, record } from './listen'
import { type LightState, Wave, type WaveHandle } from './Wave'

export function LivePill({
  onVoiceTurn,
  onEnd,
  externalState,
  onWordBeatRef,
}: {
  onVoiceTurn: (file: DeviceFile) => Promise<void>
  onEnd: () => void
  externalState?: LightState | undefined
  onWordBeatRef?: ((beat: () => void) => void) | undefined
}) {
  const { color, font, radius, space } = useTheme()
  const [internalLight, setInternalLight] = useState<LightState>('listening')
  const [muted, setMuted] = useState(false)
  const wave = useRef<WaveHandle>(null)
  const recording = useRef<Recording | null>(null)
  const mounted = useRef(true)
  const busy = useRef(false)

  const light = externalState ?? internalLight

  useEffect(() => {
    onWordBeatRef?.(() => {
      wave.current?.beat()
    })
  }, [onWordBeatRef])

  const stopRecording = useCallback(() => {
    try {
      recording.current?.cancel()
    } catch {}
    recording.current = null
  }, [])

  const startListening = useCallback(async () => {
    if (!mounted.current || muted || busy.current) return
    stopRecording()
    setInternalLight('listening')
    try {
      const rec = await record(
        (val) => {
          if (mounted.current) wave.current?.level(val)
        },
        (clip: Clip) => {
          if (!mounted.current) return
          if (clip.heardSpeech && clip.file) {
            busy.current = true
            setInternalLight('thinking')
            void onVoiceTurn(clip.file)
              .catch(() => {
                if (mounted.current) setInternalLight('resting')
              })
              .finally(() => {
                busy.current = false
                if (mounted.current && !muted) {
                  void startListening()
                }
              })
          } else {
            // No speech heard or quiet timeout: listen again
            if (mounted.current && !muted && !busy.current) {
              void startListening()
            }
          }
        },
      )
      if (mounted.current) {
        recording.current = rec
      } else {
        rec.cancel()
      }
    } catch {
      if (mounted.current) setInternalLight('resting')
    }
  }, [muted, onVoiceTurn, stopRecording])

  useEffect(() => {
    mounted.current = true
    if (!muted && !externalState) {
      void startListening()
    }
    return () => {
      mounted.current = false
      stopRecording()
    }
  }, [muted, externalState, startListening, stopRecording])

  const toggleMute = () => {
    if (muted) {
      setMuted(false)
    } else {
      setMuted(true)
      stopRecording()
      setInternalLight('resting')
    }
  }

  const end = () => {
    stopRecording()
    onEnd()
  }

  return (
    <View
      accessibilityLabel="Live voice mode"
      style={[
        styles.pill,
        {
          backgroundColor: color.surface,
          borderColor: color.border,
          borderRadius: radius.pill,
          paddingHorizontal: space.md,
          paddingVertical: space.xs,
          gap: space.sm,
        },
      ]}
    >
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={muted ? 'Unmute' : 'Mute'}
        onPress={toggleMute}
        style={[
          styles.actionButton,
          {
            backgroundColor: muted ? color.accentFill : color.surfaceMuted,
            borderRadius: radius.pill,
          },
        ]}
      >
        <Text
          style={{
            color: muted ? color.accentText : color.text,
            fontSize: font.size.md,
          }}
        >
          {muted ? '🔇' : '🎙'}
        </Text>
      </Pressable>

      <View style={styles.waveContainer}>
        <Wave
          ref={wave}
          state={light}
          label="Live wave"
          onPress={() => {
            if (muted) toggleMute()
          }}
        />
      </View>

      <Pressable
        accessibilityRole="button"
        accessibilityLabel="End voice mode"
        onPress={end}
        style={[
          styles.actionButton,
          {
            backgroundColor: color.surfaceMuted,
            borderRadius: radius.pill,
          },
        ]}
      >
        <Text style={{ color: color.text, fontSize: font.size.md, fontWeight: '700' }}>✕</Text>
      </Pressable>
    </View>
  )
}

const styles = StyleSheet.create({
  pill: {
    height: 56,
    flexDirection: 'row',
    alignItems: 'center',
    borderWidth: 1,
    elevation: 6,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: 3 },
    shadowOpacity: 0.15,
    shadowRadius: 6,
  },
  actionButton: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  waveContainer: {
    flex: 1,
    height: 44,
    justifyContent: 'center',
  },
})
