import { clientId, type DeviceFile, type LiveVoice, soundsFinished } from '@pa-sakha/ts-core'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Animated, Pressable, StyleSheet, Text, Vibration, View } from 'react-native'
import { Icon } from '../Icon'
import { useTheme } from '../theme'
import { type Clip, type Recording, record, type Watcher, watchForSpeech } from './listen'
import { type Streamed, streamed } from './live'
import { type LightState, Wave, type WaveHandle } from './Wave'

/**
 * Floating Live voice pill over the conversation (Report 39 Section 3.4, A29, A30).
 * One dark capsule holds the four-harmonic wave and is the one thing to tap (talk, send, stop),
 * with the word for what a tap does drawn inside it; a hold on it mutes; an end button closes.
 * With `waitForTap` (the app opened in voice mode, A-93) nothing is heard until the wave is
 * tapped; after that it listens hands-free between replies, a tap on the wave while listening
 * sends what was said at once, and it never listens while Sakha thinks or speaks, so its own
 * voice is never heard as the person's. The line under the pill says "Listening" only once the
 * microphone is open (a short buzz marks it), changes when speech is first heard, a thin bar
 * drains through the quiet that will send what was said, and "Sent" shows for a beat before
 * "Thinking" (report 48 D2). With `live` giving a socket, each utterance is streamed
 * over it as it is said and handed to `onVoiceTurn` with no file (docs/architecture/live-voice.md).
 * A line under the pill always says what it is doing and what a tap on the wave does; a tap
 * while Sakha speaks stops it (`onInterrupt`) and listens, and so does talking over it when
 * `bargeIn` says this phone has that on (A-96), with what was said over it heard first.
 */
export function LivePill({
  onVoiceTurn,
  onEnd,
  externalState,
  onWordBeatRef,
  onEarlyWords,
  waitForTap = false,
  live,
  onInterrupt,
  bargeIn,
  note,
}: {
  onVoiceTurn: (
    file: DeviceFile | null,
    earlyPromise?: Promise<string | null>,
    said?: Streamed,
  ) => Promise<void>
  onEnd: () => void
  externalState?: LightState | undefined
  onWordBeatRef?: ((beat: () => void) => void) | undefined
  onEarlyWords?: ((file: DeviceFile) => Promise<string | null>) | undefined
  waitForTap?: boolean
  /** The live voice socket, when this phone has it on. */
  live?: (() => LiveVoice | null) | undefined
  /** Stops Sakha speaking, so the pill listens at once. */
  onInterrupt?: (() => void) | undefined
  /** Whether talking over Sakha stops it on this phone. */
  bargeIn?: (() => Promise<boolean>) | undefined
  /** Something the person should know about this reply (a sentence with no voice), shown in
   * place of the state line until the next turn. */
  note?: string | undefined
}) {
  const { color, radius, space, font } = useTheme()
  const [armed, setArmed] = useState(!waitForTap)
  const [internalLight, setInternalLight] = useState<LightState>(
    waitForTap ? 'resting' : 'listening',
  )
  const answering = useRef(externalState)
  answering.current = externalState
  // Read when listening starts, so a new function each render does not restart the microphone.
  const liveRef = useRef(live)
  liveRef.current = live
  // The utterance the live socket is being sent, until it is handed to `onVoiceTurn`.
  const utterance = useRef<Streamed | null>(null)
  const [muted, setMuted] = useState(false)
  // The person has talked long enough that this is a dump: only a long quiet or a tap ends it.
  const [long, setLong] = useState(false)
  // The microphone is being opened: not yet listening, whatever the light says.
  const [opening, setOpening] = useState(false)
  // Speech has been heard in this listen.
  const [heard, setHeard] = useState(false)
  // What was said is on its way, for a beat.
  const [sent, setSent] = useState(false)
  const sentTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  // How much of the quiet that sends has passed, 0 to 1, drawn without a render.
  const drain = useRef(new Animated.Value(0)).current
  const wave = useRef<WaveHandle>(null)
  const recording = useRef<Recording | null>(null)
  const earlyWords = useRef<Promise<string | null> | null>(null)
  const mounted = useRef(true)
  const busy = useRef(false)
  // The microphone that heard someone talk over Sakha, still open: the next listen takes it
  // with what was said, so nothing said while listening starts is lost.
  const handed = useRef<Watcher | null>(null)
  // The latest of what the chat passes in, read when used: the chat makes new functions each
  // time it draws, and a listen restarted on each of them cut the person off mid-sentence.
  const given = useRef({ onVoiceTurn, onEarlyWords, onInterrupt, bargeIn })
  given.current = { onVoiceTurn, onEarlyWords, onInterrupt, bargeIn }
  const mutedNow = useRef(muted)
  mutedNow.current = muted
  // Which listen is the current one: an older one's clip or end starts nothing.
  const listens = useRef(0)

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
    utterance.current?.cancel()
    utterance.current = null
  }, [])

  const startListening = useCallback(async () => {
    if (!mounted.current || mutedNow.current || busy.current || answering.current) return
    const mine = ++listens.current
    stopRecording()
    setOpening(true)
    setLong(false)
    setHeard(false)
    drain.setValue(0)
    earlyWords.current = null
    const socket = liveRef.current?.() ?? null
    const said = socket
      ? streamed(socket, clientId(), (text) => {
          if (soundsFinished(text)) recording.current?.settle()
        })
      : null
    utterance.current = said
    const from = handed.current
    handed.current = null
    try {
      const rec = await record(
        (val) => {
          if (mounted.current) wave.current?.level(val)
        },
        (clip: Clip) => {
          if (!mounted.current || mine !== listens.current) return
          if (utterance.current === said) utterance.current = null
          if (clip.heardSpeech && (clip.file || said)) {
            busy.current = true
            setInternalLight('thinking')
            setSent(true)
            if (sentTimer.current) clearTimeout(sentTimer.current)
            sentTimer.current = setTimeout(() => {
              if (mounted.current) setSent(false)
            }, SENT_SHOWN_MS)
            const early = clip.sameAsEarly ? earlyWords.current : null
            earlyWords.current = null
            void given.current
              .onVoiceTurn(clip.file, early ?? undefined, said ?? undefined)
              .catch(() => {
                if (mounted.current && mine === listens.current) setInternalLight('trouble')
              })
              .finally(() => {
                // A tap or talking over Sakha has started a newer listen already.
                if (mine !== listens.current) return
                busy.current = false
                if (mounted.current && !mutedNow.current) void startListening()
              })
          } else {
            earlyWords.current = null
            said?.cancel()
            // No speech heard or quiet timeout: listen again
            if (mounted.current && !mutedNow.current && !busy.current) void startListening()
          }
        },
        (file) => {
          const onEarlyWords = given.current.onEarlyWords
          if (mounted.current && mine === listens.current && onEarlyWords) {
            const heard = onEarlyWords(file).catch(() => null)
            earlyWords.current = heard
            void heard.then((transcript) => {
              if (transcript && earlyWords.current === heard && soundsFinished(transcript)) {
                recording.current?.settle()
              }
            })
          }
        },
        () => {
          if (mounted.current) setLong(true)
        },
        said
          ? { frame: said.frame, pause: said.peek, speech: said.speaking, stretch: said.pause }
          : undefined,
        from ?? undefined,
        {
          speech: () => {
            if (mounted.current && mine === listens.current) setHeard(true)
          },
          quiet: (fraction) => {
            if (mine === listens.current) drain.setValue(fraction)
          },
        },
      )
      if (mounted.current && mine === listens.current) {
        recording.current = rec
        setOpening(false)
        setInternalLight('listening')
        try {
          Vibration.vibrate(OPEN_BUZZ_MS)
        } catch {}
      } else {
        rec.cancel()
      }
    } catch {
      said?.cancel()
      if (utterance.current === said) utterance.current = null
      if (mounted.current && mine === listens.current) {
        setOpening(false)
        setInternalLight('trouble')
      }
    }
  }, [stopRecording, drain])

  useEffect(() => {
    mounted.current = true
    if (armed && !muted && !externalState) {
      void startListening()
    }
    return () => {
      mounted.current = false
      stopRecording()
      if (sentTimer.current) clearTimeout(sentTimer.current)
    }
  }, [armed, muted, externalState, startListening, stopRecording])
  // A microphone handed on and never taken (muted meanwhile, or the pill gone) is let go.
  useEffect(
    () => () => {
      void handed.current?.stop()
      handed.current = null
    },
    [],
  )

  const interrupt = useCallback(() => {
    busy.current = false
    listens.current += 1 // the turn's end is not this listen's to restart
    given.current.onInterrupt?.()
  }, [])

  // While Sakha speaks, talking over it stops it and listens, when this phone has that on.
  const canInterrupt = Boolean(onInterrupt)
  const canBargeIn = Boolean(bargeIn)
  useEffect(() => {
    const ask = given.current.bargeIn
    if (light !== 'speaking' || muted || !canInterrupt || !canBargeIn || !ask) return
    let gone = false
    let watching: Watcher | null = null
    void (async () => {
      if (!(await ask().catch(() => false)) || gone) return
      const watcher = await watchForSpeech((heard) => {
        if (gone) return
        gone = true
        watching = null // handed on, not stopped: the next listen takes the microphone
        void handed.current?.stop()
        handed.current = heard
        interrupt()
      })
      if (!gone) watching = watcher
      else if (watcher !== handed.current) void watcher?.stop() // not the one handed on
    })()
    return () => {
      gone = true
      void watching?.stop()
    }
  }, [light, muted, canInterrupt, canBargeIn, interrupt])

  const letGo = () => {
    void handed.current?.stop()
    handed.current = null
  }

  const toggleMute = () => {
    if (muted) {
      setMuted(false)
    } else {
      setMuted(true)
      letGo()
      stopRecording()
      setInternalLight('resting')
    }
  }

  const end = () => {
    letGo()
    stopRecording()
    onEnd()
  }

  const listening = armed && !muted && !opening && light === 'listening'
  const shown = muted
    ? 'Muted. Hold the wave to unmute.'
    : !armed
      ? 'Tap the wave to talk.'
      : opening
        ? 'Opening the microphone...'
        : note
          ? note
          : light === 'listening'
            ? long
              ? "Take your time. Tap Send when you're done."
              : heard
                ? 'Go on. A pause sends it, or tap Send.'
                : "Listening. Speak when you're ready."
            : light === 'thinking'
              ? sent
                ? 'Sent.'
                : 'Thinking...'
              : light === 'speaking'
                ? onInterrupt
                  ? 'Speaking. Tap the wave to talk.'
                  : 'Speaking.'
                : light === 'trouble'
                  ? 'Something went wrong. Tap the wave to try again.'
                  : 'Tap the wave to talk.'

  return (
    <View style={{ gap: space.xs }}>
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
        <View style={styles.waveContainer}>
          <Wave
            ref={wave}
            state={light}
            label={
              muted
                ? 'Unmute'
                : !armed
                  ? 'Tap to talk'
                  : light === 'listening'
                    ? 'Done talking'
                    : light === 'speaking' && onInterrupt
                      ? 'Stop and talk'
                      : light === 'trouble'
                        ? 'Try again'
                        : 'Live wave'
            }
            caption={
              muted
                ? 'Muted'
                : opening
                  ? undefined
                  : !armed || light === 'resting' || light === 'trouble'
                    ? 'Talk'
                    : light === 'listening'
                      ? 'Send'
                      : light === 'speaking' && onInterrupt
                        ? 'Stop'
                        : undefined
            }
            style={[styles.waveButton, { borderRadius: radius.pill }]}
            onPress={() => {
              if (muted) toggleMute()
              else if (!armed) setArmed(true)
              else if (light === 'listening') recording.current?.finish()
              else if (light === 'speaking' && onInterrupt) interrupt()
              else if (light === 'resting' || light === 'trouble') void startListening()
            }}
            onLongPress={toggleMute}
          />
          {listening && heard ? (
            <Animated.View
              pointerEvents="none"
              testID="quiet-drain"
              style={[
                styles.drain,
                {
                  backgroundColor: color.accentFill,
                  transform: [
                    { scaleX: drain.interpolate({ inputRange: [0, 1], outputRange: [1, 0] }) },
                  ],
                },
              ]}
            />
          ) : null}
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
      <Text
        testID="live-state"
        accessibilityLiveRegion="polite"
        style={{ color: color.textMuted, fontSize: font.size.sm, textAlign: 'center' }}
      >
        {shown}
      </Text>
    </View>
  )
}

/** "Sent." shows this long before "Thinking...". */
export const SENT_SHOWN_MS = 700
/** The buzz that marks the microphone open. */
const OPEN_BUZZ_MS = 15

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
    width: 44,
    height: 44,
    alignItems: 'center',
    justifyContent: 'center',
  },
  waveContainer: {
    flex: 1,
    height: 44,
    justifyContent: 'center',
  },
  waveButton: {
    width: '100%',
    height: 44,
  },
  drain: {
    position: 'absolute',
    left: 16,
    right: 16,
    bottom: 4,
    height: 2,
    borderRadius: 1,
    transformOrigin: 'left',
  },
})
