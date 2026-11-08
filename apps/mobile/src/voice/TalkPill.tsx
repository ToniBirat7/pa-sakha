import { NO_FRONT, type TalkEvents, type TalkVoice } from '@pa-sakha/ts-core'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Vibration } from 'react-native'
import { type Microphone, openMicrophone } from './listen'
import type { Speaking } from './speak'
import { type LightState, type VoiceAction, VoiceDock, type WaveHandle } from './Wave'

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
// A second and a half still: long enough for the stream's tail to arrive over a slow mobile
// link. A player that never started (still at 0) is given six seconds before the turn is
// taken as over, so a slow start is not cut.
const STALL_TICKS = 6
const NEVER_STARTED_TICKS = 24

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
  /** A turn was stored: the chat reads the conversation again; `needsYes` when it ended on an
   * action waiting for approval, so the chat brings its card into view. */
  onChanged: (needsYes?: boolean) => void
  /** The server has no front: the chat shows the Live pill instead. */
  onUnavailable: () => void
  onEnd: () => void
  /** The app opened in voice mode (A-93): nothing is heard until the wave is tapped, so what
   * is said in the room as the app opens is never a turn. */
  waitForTap?: boolean
}) {
  const [armed, setArmed] = useState(!waitForTap)
  const [phase, setPhase] = useState<Phase>(waitForTap ? 'waiting' : 'opening')
  const [caption, setCaption] = useState('')
  const [trouble, setTrouble] = useState('')
  // The front is looking something up for this turn (a search takes about ten seconds).
  const [looking, setLooking] = useState(false)
  // Requests the brain is still at past Talk's cap: the front said so and the talk went on;
  // each result comes as a late turn, said by the front or read by the device.
  const [pending, setPending] = useState(0)
  // One of them waits in line behind the person's other turns (a task, report 52 section 4).
  const [inLine, setInLine] = useState(false)
  // The last turn ended on an action that waits for the person's yes on the screen (ADR
  // 0010): the card is in the chat, and the dock says so until the next turn.
  const [needsYes, setNeedsYes] = useState(false)
  const wave = useRef<WaveHandle>(null)
  const voice = useRef<TalkVoice | null>(null)
  const mic = useRef<Microphone | null>(null)
  const openings = useRef(0) // which opening of Talk is the current one (`start`)
  const player = useRef<Player | null>(null)
  const reading = useRef<Speaking | null>(null)
  // The turn's voice levels in its own time (`level` events); applied as the player reaches
  // each, so the wave follows the voice as it is heard, not as it was sent.
  const levels = useRef<{ at: number; v: number }[]>([])
  const levelAt = useRef(0)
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
      levels.current = []
      levelAt.current = 0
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
      if (still >= (at > 0 ? STALL_TICKS : NEVER_STARTED_TICKS)) finished(p)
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
    // Each opening has its number, and one the person ended while it awaited (End, leaving
    // the chat) stops at its next step: no socket or microphone is left open with no pill.
    const mine = ++openings.current
    const ended = () => mine !== openings.current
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
        setNeedsYes(false)
        if (heard) setCaption(heard)
        show('thinking')
      },
      working: (heard, queued) => {
        setPending((n) => n + 1)
        if (queued) setInLine(true)
        if (heard) setCaption(heard)
      },
      searching: () => {
        turnDone.current = false
        setLooking(true)
        show('thinking')
      },
      audio: (path) => play(path),
      level: (v, at) => levels.current.push({ at, v }),
      read: (text, cloud) => read(text, cloud),
      turn: (_said, turn, late) => {
        if (late)
          setPending((n) => {
            if (n <= 1) setInLine(false)
            return Math.max(0, n - 1)
          })
        const yes = (turn.approvals?.length ?? 0) > 0
        setNeedsYes(yes)
        given.current.onChanged(yes)
      },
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
        if (ended()) return // an opening the person ended: the current one is not touched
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
    if (ended()) {
      talk?.close()
      return
    }
    if (!talk) {
      given.current.onUnavailable()
      return
    }
    voice.current = talk
    overSakha.current = (await session.bargeIn?.()) ?? false
    if (ended()) {
      talk.close()
      return
    }
    let opened: Awaited<ReturnType<typeof openMicrophone>>
    try {
      opened = await openMicrophone((pcm) => {
        if (paused.current) return
        // While Sakha speaks, silence in place of the microphone: its own voice is not heard.
        talk.frame(sounding() && !overSakha.current ? new ArrayBuffer(pcm.byteLength) : pcm)
      })
    } catch (e) {
      talk.close()
      if (ended()) return
      voice.current = null
      setTrouble(e instanceof Error ? e.message : 'The microphone could not start.')
      setPhase('trouble')
      return
    }
    if (ended()) {
      void opened.stop()
      talk.close()
      return
    }
    mic.current = opened
    talk.start()
  }, [play, quiet, read, session, settle, show, sounding, watchEnd])

  useEffect(() => {
    if (!armed) return
    void start()
    return () => {
      openings.current += 1
      voice.current?.close()
      voice.current = null
      void mic.current?.stop()
      mic.current = null
      quiet()
    }
  }, [armed, start, quiet])

  // The wave follows the microphone while listening and Sakha's voice while it speaks, with
  // no render (`WaveHandle`); a voice with no levels (the device's own) beats instead.
  useEffect(() => {
    const follow = setInterval(() => {
      const now = phaseNow.current
      if (now === 'listening' || now === 'hearing') {
        wave.current?.level(mic.current?.level() ?? 0)
      } else if (now === 'speaking' && player.current) {
        const at = (player.current.currentTime ?? 0) * 1000
        let v: number | null = null
        for (const l of levels.current) if (l.at <= at) v = l.v
        if (v !== null) {
          levelAt.current = Date.now()
          wave.current?.level(v)
        }
      }
    }, LEVEL_MS)
    const beats = setInterval(() => {
      if (phaseNow.current === 'speaking' && Date.now() - levelAt.current > BEAT_MS * 3)
        wave.current?.beat()
    }, BEAT_MS)
    return () => {
      clearInterval(follow)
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
      ? 'Tap Start talking when you are ready.'
      : phase === 'opening'
        ? 'Connecting…'
        : phase === 'listening'
          ? needsYes
            ? 'Listening. Sakha needs your yes on the screen: the card is at the top of the chat.'
            : inLine
              ? 'Listening. Your request is in line; Sakha will say when it is done.'
              : pending > 0
                ? 'Listening. Sakha is still on your request and will say when it is done.'
                : 'Listening. Just talk; Sakha answers when you stop.'
          : phase === 'hearing'
            ? caption
            : phase === 'thinking'
              ? looking
                ? 'Looking it up on the web…'
                : 'Sakha is working on it…'
              : phase === 'speaking'
                ? 'Sakha is speaking. Stop to talk over it.'
                : phase === 'paused'
                  ? 'Muted. Sakha is not listening.'
                  : trouble

  const action: VoiceAction | null =
    phase === 'waiting'
      ? { label: 'Start talking', icon: 'mic', onPress: tap, strong: true }
      : phase === 'listening' || phase === 'hearing'
        ? // Mute and Unmute, the one microphone toggle the voice apps people know (report 55
          // section 4): nothing is sent while muted, and Sakha may finish speaking.
          { label: 'Mute', icon: 'mic-off', onPress: tap }
        : phase === 'speaking'
          ? { label: 'Stop', icon: 'stop', onPress: tap }
          : phase === 'paused'
            ? { label: 'Unmute', icon: 'mic', onPress: tap, strong: true }
            : phase === 'trouble'
              ? { label: 'Try again', icon: 'refresh', onPress: tap, strong: true }
              : null

  return (
    <VoiceDock
      ref={wave}
      label="Talk"
      state={light}
      status={phase === 'thinking' && caption ? `"${caption}"\n${line}` : line}
      statusTestID="talk-state"
      action={action}
      endLabel="End Talk"
      onEnd={end}
    />
  )
}
