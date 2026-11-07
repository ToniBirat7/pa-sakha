import { NO_FRONT, type TalkEvents, type TalkVoice } from '@pa-sakha/ts-core'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Pressable, StyleSheet, Text, Vibration, View } from 'react-native'
import { Icon } from '../Icon'
import { useTheme } from '../theme'
import { type Microphone, openMicrophone } from './listen'
import type { Speaking } from './speak'
import { type LightState, Wave, type WaveHandle } from './Wave'

let ExpoAudio: typeof import('expo-audio') | null = null
try {
  ExpoAudio = require('expo-audio')
} catch {
  ExpoAudio = null
}

/** What Talk needs of the session (`Session.talk`, `Session.talkAudio`). */
export type TalkSession = {
  talk: (events: TalkEvents) => Promise<TalkVoice | null>
  talkAudio: (path: string) => { uri: string; headers: Record<string, string> }
  bargeIn?: () => Promise<boolean>
}

type Phase =
  | 'waiting'
  | 'opening'
  | 'listening'
  | 'hearing'
  | 'thinking'
  | 'speaking'
  | 'paused'
  | 'trouble'

type Player = {
  play: () => void
  playing?: boolean
  currentTime?: number
  pause?: () => void
  release?: () => void
  remove?: () => void
  addListener?: (event: string, listener: (status: unknown) => void) => { remove?: () => void }
}

/** How often the wave is given the microphone's level, and a beat while Sakha speaks. */
const LEVEL_MS = 40
const BEAT_MS = 180
const OPEN_BUZZ_MS = 15
/** Once the server's turn is over, a player that has not moved for this long has ended: a
 * turn's stream is a WAV with no length, so Android's player may never say it finished, and
 * the pill would stay on speaking with the microphone silenced (the founder's first Talk on
 * the beta, 2026-11-07). */
const STALL_MS = 250
const STALL_TICKS = 4

/**
 * Talk (A-99, docs/architecture/talk.md): the conversation through the Live front, hands-free.
 * The microphone stays open; Google hears when the person has finished, so there is nothing to
 * send. One dark capsule holds the wave: a tap while Sakha speaks stops it, a tap while it
 * listens pauses it (nothing is heard until the next tap), and the end button closes Talk. The
 * line under it always says what is happening and what a tap does, and the person's words show
 * there as they are heard. While Sakha speaks the phone sends silence in place of the
 * microphone, so its own voice is never heard as the person's, unless this phone has talking
 * over Sakha on (A-96). With no front on the server it hands over to the Live pill
 * (`onUnavailable`).
 */
export function TalkPill({
  session,
  speakText,
  onChanged,
  onUnavailable,
  onEnd,
  waitForTap = false,
}: {
  session: TalkSession
  /** Says `text` with the device's voices (`cloud` false: a voice on the device only). */
  speakText: (text: string, cloud: boolean, onEnd: () => void) => Speaking | null
  /** A turn was stored: the chat reads the conversation again. */
  onChanged: () => void
  /** The server has no front: the chat shows the Live pill instead. */
  onUnavailable: () => void
  onEnd: () => void
  /** The app opened in voice mode (A-93): nothing is heard until the wave is tapped, so what
   * is said in the room as the app opens is never a turn. */
  waitForTap?: boolean
}) {
  const { color, radius, space, font } = useTheme()
  const [armed, setArmed] = useState(!waitForTap)
  const [phase, setPhase] = useState<Phase>(waitForTap ? 'waiting' : 'opening')
  const [caption, setCaption] = useState('')
  const [trouble, setTrouble] = useState('')
  // The front is looking something up for this turn (a search takes about ten seconds).
  const [looking, setLooking] = useState(false)
  const wave = useRef<WaveHandle>(null)
  const voice = useRef<TalkVoice | null>(null)
  const mic = useRef<Microphone | null>(null)
  const player = useRef<Player | null>(null)
  const reading = useRef<Speaking | null>(null)
  const paused = useRef(false)
  const overSakha = useRef(false)
  // The turn is over on the server; the phone may still be playing its end.
  const turnDone = useRef(true)
  const given = useRef({ onChanged, onUnavailable, speakText })
  given.current = { onChanged, onUnavailable, speakText }
  const phaseNow = useRef(phase)
  phaseNow.current = phase
  const stall = useRef<ReturnType<typeof setInterval> | null>(null)

  const sounding = useCallback(() => player.current !== null || reading.current !== null, [])

  const show = useCallback((next: Phase) => {
    if (paused.current && next !== 'trouble') next = 'paused'
    setPhase(next)
  }, [])

  const unwatch = useCallback(() => {
    if (stall.current) clearInterval(stall.current)
    stall.current = null
  }, [])

  const quiet = useCallback(() => {
    unwatch()
    const p = player.current
    player.current = null
    if (p) {
      try {
        p.pause?.()
        p.release?.()
        p.remove?.()
      } catch {}
    }
    reading.current?.stop()
    reading.current = null
  }, [unwatch])

  // Back to listening once nothing is playing and the server's turn is over.
  const settle = useCallback(() => {
    if (!sounding() && turnDone.current) {
      setCaption('')
      setLooking(false)
      show('listening')
    }
  }, [show, sounding])

  // The turn's voice is over: the microphone is heard again.
  const finished = useCallback(
    (p: Player) => {
      if (player.current !== p) return
      unwatch()
      player.current = null
      try {
        p.release?.()
        p.remove?.()
      } catch {}
      settle()
    },
    [settle, unwatch],
  )

  const play = useCallback(
    (path: string) => {
      quiet()
      if (!ExpoAudio?.createAudioPlayer) return
      const source = session.talkAudio(path)
      const p = ExpoAudio.createAudioPlayer(source) as unknown as Player
      player.current = p
      p.addListener?.('playbackStatusUpdate', (status: unknown) => {
        const st = status as {
          didJustFinish?: boolean
          playbackState?: string
          error?: string | null
        } | null
        if (st?.didJustFinish || st?.playbackState === 'ended' || st?.error) finished(p)
      })
      p.play()
      show('speaking')
    },
    [finished, quiet, session, show],
  )

  // After the server's turn is over, the voice still playing is let finish, and a player
  // that stopped moving is taken as ended.
  const watchEnd = useCallback(() => {
    const p = player.current
    if (!p || stall.current) return
    let last = -1
    let still = 0
    stall.current = setInterval(() => {
      if (player.current !== p) {
        unwatch()
        return
      }
      const at = p.currentTime ?? 0
      still = !p.playing && at === last ? still + 1 : 0
      last = at
      if (still >= STALL_TICKS) finished(p)
    }, STALL_MS)
  }, [finished, unwatch])

  const read = useCallback(
    (text: string, cloud: boolean) => {
      reading.current?.stop()
      const said = given.current.speakText(text, cloud, () => {
        if (reading.current === said) reading.current = null
        settle()
      })
      reading.current = said
      if (said) show('speaking')
    },
    [settle, show],
  )

  const start = useCallback(async () => {
    setTrouble('')
    show('opening')
    const events: TalkEvents = {
      ready: () => {
        Vibration.vibrate(OPEN_BUZZ_MS)
        if (!sounding()) show('listening')
      },
      hearing: (text) => {
        turnDone.current = false
        setCaption(text)
        if (!sounding()) show('hearing')
      },
      thinking: (heard) => {
        turnDone.current = false
        if (heard) setCaption(heard)
        show('thinking')
      },
      searching: () => {
        turnDone.current = false
        setLooking(true)
        show('thinking')
      },
      audio: (path) => play(path),
      read: (text, cloud) => read(text, cloud),
      turn: () => given.current.onChanged(),
      kept: () => given.current.onChanged(),
      interrupted: () => {
        quiet()
        settle()
      },
      done: () => {
        turnDone.current = true
        watchEnd()
        settle()
      },
      reconnecting: () => show('opening'),
      closed: (code) => {
        void mic.current?.stop()
        mic.current = null
        voice.current = null
        if (code === NO_FRONT) {
          given.current.onUnavailable()
          return
        }
        setTrouble(
          code === 4402
            ? 'Voice is used up for today. Type instead.'
            : 'Talk could not connect. Tap to try again.',
        )
        setPhase('trouble')
      },
    }
    let talk: TalkVoice | null
    try {
      talk = await session.talk(events)
    } catch {
      talk = null
    }
    if (!talk) {
      given.current.onUnavailable()
      return
    }
    voice.current = talk
    overSakha.current = (await session.bargeIn?.()) ?? false
    try {
      mic.current = await openMicrophone((pcm) => {
        if (paused.current) return
        // While Sakha speaks, silence in place of the microphone: its own voice is not heard.
        talk.frame(sounding() && !overSakha.current ? new ArrayBuffer(pcm.byteLength) : pcm)
      })
    } catch (e) {
      talk.close()
      voice.current = null
      setTrouble(e instanceof Error ? e.message : 'The microphone could not start.')
      setPhase('trouble')
      return
    }
    talk.start()
  }, [play, quiet, read, session, settle, show, sounding, watchEnd])

  useEffect(() => {
    if (!armed) return
    void start()
    return () => {
      voice.current?.close()
      voice.current = null
      void mic.current?.stop()
      mic.current = null
      quiet()
    }
  }, [armed, start, quiet])

  // The wave follows the microphone while listening and beats while Sakha speaks, with no
  // render (`WaveHandle`).
  useEffect(() => {
    const levels = setInterval(() => {
      const now = phaseNow.current
      if (now === 'listening' || now === 'hearing') wave.current?.level(mic.current?.level() ?? 0)
    }, LEVEL_MS)
    const beats = setInterval(() => {
      if (phaseNow.current === 'speaking') wave.current?.beat()
    }, BEAT_MS)
    return () => {
      clearInterval(levels)
      clearInterval(beats)
    }
  }, [])

  const tap = () => {
    if (phase === 'waiting') {
      setArmed(true)
    } else if (phase === 'trouble') {
      void start()
    } else if (phase === 'speaking') {
      voice.current?.stop()
      quiet()
      turnDone.current = true
      settle()
    } else if (phase === 'paused') {
      paused.current = false
      Vibration.vibrate(OPEN_BUZZ_MS)
      settle()
      if (!turnDone.current) setPhase('thinking')
    } else if (phase === 'listening' || phase === 'hearing') {
      paused.current = true
      setCaption('')
      setPhase('paused')
    }
  }

  const end = () => {
    voice.current?.close()
    voice.current = null
    void mic.current?.stop()
    mic.current = null
    quiet()
    onEnd()
  }

  const light: LightState =
    phase === 'listening' || phase === 'hearing'
      ? 'listening'
      : phase === 'thinking'
        ? 'thinking'
        : phase === 'speaking'
          ? 'speaking'
          : phase === 'trouble'
            ? 'trouble'
            : 'resting'

  const line =
    phase === 'waiting'
      ? 'Tap the wave to start talking.'
      : phase === 'opening'
        ? 'Connecting…'
        : phase === 'listening'
          ? 'Just talk. Sakha answers when you stop.'
          : phase === 'hearing'
            ? caption
            : phase === 'thinking'
              ? looking
                ? 'Looking it up on the web…'
                : 'Sakha is working on it…'
              : phase === 'speaking'
                ? 'Speaking. Tap the wave to stop.'
                : phase === 'paused'
                  ? 'Paused. Tap the wave to talk.'
                  : trouble

  return (
    <View style={{ gap: space.xs }}>
      <View
        accessibilityLabel="Talk"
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
              phase === 'waiting'
                ? 'Tap to talk'
                : phase === 'speaking'
                  ? 'Stop'
                  : phase === 'paused'
                    ? 'Talk'
                    : phase === 'trouble'
                      ? 'Try again'
                      : phase === 'listening' || phase === 'hearing'
                        ? 'Pause'
                        : 'Talk wave'
            }
            caption={
              phase === 'waiting'
                ? 'Talk'
                : phase === 'speaking'
                  ? 'Stop'
                  : phase === 'paused'
                    ? 'Paused'
                    : phase === 'trouble'
                      ? 'Try again'
                      : undefined
            }
            style={[styles.waveButton, { borderRadius: radius.pill }]}
            onPress={tap}
          />
        </View>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="End Talk"
          onPress={end}
          style={[
            styles.actionButton,
            { backgroundColor: color.surfaceMuted, borderRadius: radius.pill },
          ]}
        >
          <Icon name="x" size={20} color={color.text} />
        </Pressable>
      </View>
      <Text
        testID="talk-state"
        accessibilityLiveRegion="polite"
        numberOfLines={2}
        style={{ color: color.textMuted, fontSize: font.size.sm, textAlign: 'center' }}
      >
        {phase === 'thinking' && caption ? `"${caption}"\n${line}` : line}
      </Text>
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
})
