import { type DeviceFile, soundsFinished } from '@pa-sakha/ts-core'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Pressable, StyleSheet, View } from 'react-native'
import { Icon } from '../Icon'
import { useTheme } from '../theme'
import { type Clip, type Recording, record } from './listen'
import { type LightState, Wave, type WaveHandle } from './Wave'

/**
 * Floating Live voice pill over the conversation (Report 39 Section 3.4, A29, A30).
 * Displays mute toggle, animated four-harmonic wave, and end button using thin line icons.
 */
export function LivePill({
  onVoiceTurn,
  onEnd,
  externalState,
  onWordBeatRef,
  onEarlyWords,
}: {
  onVoiceTurn: (file: DeviceFile, earlyPromise?: Promise<string | null>) => Promise<void>
  onEnd: () => void
  externalState?: LightState | undefined
  onWordBeatRef?: ((beat: () => void) => void) | undefined
  onEarlyWords?: ((file: DeviceFile) => Promise<string | null>) | undefined
}) {
  const { color, radius, space } = useTheme()
  const [internalLight, setInternalLight] = useState<LightState>('listening')
  const [muted, setMuted] = useState(false)
  const wave = useRef<WaveHandle>(null)
  const recording = useRef<Recording | null>(null)
  const earlyWords = useRef<Promise<string | null> | null>(null)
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
    earlyWords.current = null
  }, [])

  const startListening = useCallback(async () => {
    if (!mounted.current || muted || busy.current) return
    stopRecording()
    setInternalLight('listening')
    earlyWords.current = null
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
            const early = clip.sameAsEarly ? earlyWords.current : null
            earlyWords.current = null
            void onVoiceTurn(clip.file, early ?? undefined)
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
            earlyWords.current = null
            // No speech heard or quiet timeout: listen again
            if (mounted.current && !muted && !busy.current) {
              void startListening()
            }
          }
        },
        (file) => {
          if (mounted.current && onEarlyWords) {
            const heard = onEarlyWords(file).catch(() => null)
            earlyWords.current = heard
            void heard.then((transcript) => {
              if (transcript && earlyWords.current === heard && soundsFinished(transcript)) {
                recording.current?.settle()
              }
            })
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
  }, [muted, onEarlyWords, onVoiceTurn, stopRecording])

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
        <Icon
          name={muted ? 'microphone-off' : 'microphone'}
          size={20}
          color={muted ? color.accentText : color.text}
        />
      </Pressable>

      <View style={styles.waveContainer}>
        <Wave
          ref={wave}
          state={light}
          label="Live wave"
          style={styles.waveButton}
          canvasStyle={styles.waveCanvas}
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
        <Icon name="x" size={20} color={color.text} />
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
    overflow: 'hidden',
  },
  waveButton: {
    width: '100%',
    height: 44,
    borderRadius: 22,
  },
  waveCanvas: {
    width: '100%',
    height: 44,
  },
})
