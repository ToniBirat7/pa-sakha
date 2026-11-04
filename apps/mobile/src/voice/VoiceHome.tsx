import {
  argLabel,
  asSentence,
  type CloudSaid,
  clientId,
  type DeviceFile,
  decisionText,
  heardUpTo,
  isSpokenApprovalYes,
  LiveError,
  type LiveVoice,
  type LiveWords,
  parseSpokenChoice,
  readAlong,
  type Schemas,
  sentencesFrom,
  soundsFinished,
  spokenTurnText,
} from '@pa-sakha/ts-core'
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  KeyboardAvoidingView,
  Pressable,
  ScrollView,
  StatusBar,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native'
import { Icon } from '../Icon'
import type { Session } from '../session'
import { HoldButton } from './Hold'
import {
  askMicrophone,
  type Clip,
  microphoneAllowed,
  type Recording,
  record,
  type Watcher,
  watchForSpeech,
} from './listen'
import { replyOver, type Source, type Streamed, streamed, wordsOf } from './live'
import { vh } from './palette'
import { type Cloud, openVoice, type Speaking, speak, warmVoices } from './speak'
import { type LightState, Wave, type WaveHandle } from './Wave'

export type VoiceSession = Pick<
  Session,
  'say' | 'approvals' | 'decide' | 'questions' | 'answer'
> & {
  voice?: (file: DeviceFile, id?: string) => Promise<Schemas['VoiceOut']>
  words?: (file: DeviceFile) => Promise<Schemas['WordsOut']>
  cloudSpeech?: (text: string, signal?: AbortSignal, waiting?: boolean) => Promise<CloudSaid>
  /** The live voice socket when this phone has it on, else null (`Session.live`). */
  live?: () => Promise<LiveVoice | null>
  /** Whether talking over Sakha stops it on this phone (`Session.bargeIn`, A-96). */
  bargeIn?: () => Promise<boolean>
  /** How much of a spoken reply was heard before it was talked over or stopped (V15). */
  heard?: (saidId: string, said: string) => Promise<void>
}

export type NavTab = 'today' | 'talk' | 'chat' | 'knowledge' | 'settings'

type Card = Schemas['ActionCard']
type Asked = Schemas['QuestionCard']
type Turn = Schemas['TurnOut']

/** A spoken or typed choice shows on its card this long before it is sent (the spec). */
export const CHOICE_SHOWN_MS = 800
/** A tapped card needs less: the finger already said which (report 35). */
export const CHOICE_TAPPED_MS = 240

const DEVANAGARI = /[ऀ-ॿ]/
const NUMERALS = ['१', '२', '३', '४', '५', '६', '७', '८', '९']

const LABELS: Record<LightState, string> = {
  resting: 'Tap to talk',
  listening: 'Listening',
  thinking: 'Thinking',
  speaking: 'Speaking',
  choosing: 'Your choice',
  trouble: '',
}

const PRESS: Record<LightState, string> = {
  resting: 'Talk to Sakha',
  listening: 'Done speaking',
  thinking: 'Thinking',
  speaking: 'Stop and talk',
  choosing: 'Answer by voice',
  trouble: 'Try again',
}

/** The words of `text`, each with where it starts, for captions that follow the voice. */
function words(text: string): { word: string; at: number }[] {
  return [...text.matchAll(/\S+\s*/g)].map((m) => ({ word: m[0], at: m.index ?? 0 }))
}

/** The voice home on Android (ADR 0035, docs/product/voice-home-design.md, A21): Sakha's light,
 * the words of the current exchange, and any choice or approval, answered by voice, tap or
 * typing. */
export function VoiceHome({
  session,
  listenAtOnce = false,
  onOpen,
  onUpdated,
}: {
  session: VoiceSession
  listenAtOnce?: boolean
  onOpen: (tab: NavTab) => void
  onUpdated?: () => void
}) {
  const [light, setLight] = useState<LightState>('resting')
  const [note, setNote] = useState('')
  const [heard, setHeard] = useState('')
  const [reply, setReply] = useState('')
  const [wordSpan, setWordSpan] = useState<{ from: number; to: number }>({
    from: Number.POSITIVE_INFINITY,
    to: Number.POSITIVE_INFINITY,
  })
  const [quiet, setQuiet] = useState(false)
  const [asked, setAsked] = useState<Asked[]>([])
  const [pending, setPending] = useState<Card[]>([])
  const [picked, setPicked] = useState<string[]>([])
  const [approveLit, setApproveLit] = useState(false)
  const [deciding, setDeciding] = useState(false)
  const [typing, setTyping] = useState(false)
  const [typed, setTyped] = useState('')
  const [otherFor, setOtherFor] = useState<Asked | null>(null)
  const [needsMicPrompt, setNeedsMicPrompt] = useState(false)

  const wave = useRef<WaveHandle>(null)
  const recording = useRef<Recording | null>(null)
  const listens = useRef(0)
  // The words of the clip so far, asked for at the first pause; used if nothing follows it (A28).
  const earlyWords = useRef<Promise<Schemas['WordsOut'] | null> | null>(null)
  const speaking = useRef<Speaking | null>(null)
  // Tells the server how much of the reply being said was heard, when it is stopped before
  // its end (V15).
  const cut = useRef<(() => void) | null>(null)
  const live = useRef<LiveVoice | null>(null)
  // The utterance the live socket is being sent.
  const utterance = useRef<Streamed | null>(null)
  const choiceTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const mounted = useRef(true)
  const askedRef = useRef<Asked[]>([])
  const pendingRef = useRef<Card[]>([])
  askedRef.current = asked
  pendingRef.current = pending
  const listenRef = useRef<(from?: Watcher) => void>(() => {})
  // The microphone watching for someone talking over Sakha (A-96), while it watches.
  const watching = useRef<Watcher | null>(null)

  const clearChoiceTimer = useCallback(() => {
    if (choiceTimer.current) {
      clearTimeout(choiceTimer.current)
      choiceTimer.current = null
    }
  }, [])

  const quietNow = useCallback(() => {
    cut.current?.()
    cut.current = null
    speaking.current?.stop()
    speaking.current = null
    setWordSpan({ from: Number.POSITIVE_INFINITY, to: Number.POSITIVE_INFINITY })
  }, [])

  const loadCards = useCallback(async () => {
    try {
      const [cards, questions] = await Promise.all([session.approvals(), session.questions()])
      if (mounted.current) {
        setPending(cards)
        setAsked(questions)
      }
      return { cards, questions }
    } catch {
      return { cards: pendingRef.current, questions: askedRef.current }
    }
  }, [session])

  const trouble = useCallback((message: string) => {
    if (!mounted.current) return
    setNote(message)
    setLight('trouble')
  }, [])

  /** Says `text` sentence by sentence and highlights captions; then listens for a choice or rests. */
  const say = useCallback(
    async (text: string, readout: string, afterwards: 'listen' | 'rest') => {
      if (!mounted.current) return
      setReply(text)
      quietNow()
      const done = () => {
        if (!mounted.current) return
        speaking.current = null
        setWordSpan({ from: Number.POSITIVE_INFINITY, to: Number.POSITIVE_INFINITY })
        if (afterwards === 'listen') listenRef.current()
        else setLight(askedRef.current.length > 0 ? 'choosing' : 'resting')
      }
      const onWord = (at: number) => {
        if (!mounted.current) return
        if (at < text.length) setWordSpan({ from: at, to: at + 4 })
        wave.current?.beat()
      }
      if (!readout.trim()) {
        setQuiet(false)
        setLight(askedRef.current.length > 0 ? 'choosing' : 'resting')
        return
      }
      setWordSpan({ from: 0, to: 0 })
      setLight('speaking')
      const cloud: Cloud | undefined = session.cloudSpeech
        ? (t, sig, waiting) =>
            session.cloudSpeech?.(t, sig, waiting) ?? Promise.resolve({ audio: null, off: true })
        : undefined
      const voice = speak(readout, onWord, done, cloud)
      if (!mounted.current) {
        voice?.stop()
        return
      }
      setQuiet(!voice)
      if (!voice) {
        setWordSpan({ from: Number.POSITIVE_INFINITY, to: Number.POSITIVE_INFINITY })
        setLight(askedRef.current.length > 0 ? 'choosing' : 'resting')
        return
      }
      speaking.current = voice
    },
    [quietNow, session.cloudSpeech],
  )

  const present = useCallback(
    async (turn: Turn | null | undefined) => {
      const text = turn?.reply ?? ''
      const { cards, questions } = await loadCards()
      onUpdated?.()
      if (!mounted.current) return
      setPicked([])
      setApproveLit(false)
      const q = questions[0]
      await say(text, spokenTurnText(text, questions, cards), q && !q.multi ? 'listen' : 'rest')
    },
    [loadCards, onUpdated, say],
  )

  const answer = useCallback(
    async (card: Asked, chosen: string[], other: string | null, skip = false) => {
      quietNow()
      clearChoiceTimer()
      setLight('thinking')
      setNote('')
      try {
        const turn = await session.answer(card.id, chosen, other, skip)
        await present(turn)
      } catch (e) {
        trouble(e instanceof Error ? e.message : String(e))
      }
    },
    [clearChoiceTimer, present, quietNow, session, trouble],
  )

  /** Lights the chosen card, then sends it; a tap on another card in that time changes it. */
  const choose = useCallback(
    (card: Asked, option: string, shownMs = CHOICE_SHOWN_MS) => {
      if (card.multi) {
        setPicked((now) =>
          now.includes(option) ? now.filter((o) => o !== option) : [...now, option],
        )
        return
      }
      clearChoiceTimer()
      setPicked([option])
      choiceTimer.current = setTimeout(() => {
        choiceTimer.current = null
        void answer(card, [option], null)
      }, shownMs)
    },
    [answer, clearChoiceTimer],
  )

  const decide = useCallback(
    async (card: Card, approve: boolean) => {
      if (deciding) return
      quietNow()
      setDeciding(true)
      setNote('')
      try {
        const status = await session.decide(card.id, approve)
        if (!mounted.current) return
        setApproveLit(false)
        await loadCards()
        onUpdated?.()
        const said = decisionText(status, approve)
        await say(said, said, 'rest')
      } catch (e) {
        trouble(e instanceof Error ? e.message : String(e))
      } finally {
        if (mounted.current) setDeciding(false)
      }
    },
    [deciding, loadCards, onUpdated, quietNow, say, session, trouble],
  )

  /** A message as a streamed turn: each sentence is said as soon as it is written (report 36,
   * step 1), and the cards it leaves are read out after the reply. With `source` the reply
   * comes from the live socket's turn instead of the stream route; `sameId` is the message id
   * an utterance already had on the socket, so a turn started there is answered once. */
  const chat = useCallback(
    async (text: string, source?: Source, sameId?: string) => {
      quietNow()
      setLight('thinking')
      setReply('')
      setQuiet(false)
      let then: 'listen' | 'rest' = 'rest'
      let shown = ''
      let reached = -1 // where in the reply the voice's latest word starts
      let mine: (() => void) | null = null
      const rest = () => setLight(askedRef.current.length > 0 ? 'choosing' : 'resting')
      const cloud: Cloud | undefined = session.cloudSpeech
        ? (t, sig, waiting) =>
            session.cloudSpeech?.(t, sig, waiting) ?? Promise.resolve({ audio: null, off: true })
        : undefined
      const voice = openVoice(
        (at) => {
          reached = Math.max(reached, at)
          if (at < shown.length) setWordSpan({ from: at, to: at + 4 })
          wave.current?.beat()
        },
        () => {
          if (cut.current === mine) cut.current = null
          speaking.current = null
          setWordSpan({ from: Number.POSITIVE_INFINITY, to: Number.POSITIVE_INFINITY })
          if (then === 'listen') listenRef.current()
          else rest()
        },
        () => setQuiet(true),
        cloud,
      )
      speaking.current = voice
      const read = voice
        ? readAlong(
            (sentence) => {
              setLight('speaking')
              voice.add(sentence)
            },
            () => voice.hush(),
          )
        : null
      try {
        const show = (written: string) => {
          shown = written
          setReply(written)
          read?.show(written)
        }
        // Every reply here is read aloud, typed or said: Sakha keeps it short (`spoken`).
        const id = source?.id ?? sameId ?? clientId()
        const replying = source ? source.reply(show) : session.say(text, show, id, true)
        if (voice && session.heard) {
          mine = () => {
            const at = reached
            void replying
              .then((t) => {
                // The cards read out after the reply are not part of it.
                const heard = t?.reply ? heardUpTo(t.reply, at) : null
                if (heard) return session.heard?.(id, heard)
              })
              .catch(() => {})
          }
          cut.current = mine
        }
        const turn = await replying
        if (!turn) {
          voice?.stop()
          speaking.current = null
          rest()
          return
        }
        setReply(turn.reply)
        read?.end(turn.reply)
        const { cards, questions } = await loadCards()
        onUpdated?.()
        setPicked([])
        setApproveLit(false)
        const q = questions[0]
        then = q && !q.multi ? 'listen' : 'rest'
        const more = spokenTurnText('', questions, cards).trim()
        if (more) {
          for (const s of sentencesFrom(more, turn.reply.length, true)) voice?.add(s)
        }
        voice?.close()
        if (!voice) {
          if (then === 'listen') listenRef.current()
          else rest()
        }
      } catch (e) {
        voice?.stop()
        speaking.current = null
        if (mounted.current) setTyped((now) => now || text)
        trouble(e instanceof Error ? e.message : String(e))
      }
    },
    [loadCards, onUpdated, quietNow, session, trouble],
  )

  /** Words said or typed: a choice on the open card, a yes to an approval (which only lights
   * the hold button, ADR 0010), or a new message. */
  const take = useCallback(
    async (text: string, source?: Source, sameId?: string) => {
      setHeard(text)
      setNote('')
      const question = askedRef.current[0]
      const option = question ? parseSpokenChoice(text, question.options) : null
      if (question && option) {
        choose(question, option)
        setLight('choosing')
        return
      }
      if (pendingRef.current[0] && isSpokenApprovalYes(text)) {
        setApproveLit(true)
        await say('Hold the button to approve.', 'Hold the button to approve.', 'rest')
        return
      }
      await chat(text, source, sameId)
    },
    [chat, choose, say],
  )

  // Spoken turn: words show at once (report 36 step 1), then reply is streamed sentence by sentence.
  const onClip = useCallback(
    async ({ file, heardSpeech, sameAsEarly }: Clip) => {
      recording.current = null
      if (!mounted.current) return
      const early = sameAsEarly ? earlyWords.current : null
      earlyWords.current = null
      const said = utterance.current
      utterance.current = null
      if (!heardSpeech || (!file && !said)) {
        said?.cancel()
        trouble('I did not hear anything. Tap to try again.')
        return
      }
      setLight('thinking')
      let clip = file
      let more: DeviceFile[] = []
      const socket = live.current
      if (said && socket) {
        // With no card open the words take their turn on the server at once; with one, they
        // may be a choice, so only the words come back.
        const turn = !askedRef.current[0] && !pendingRef.current[0]
        let heard: LiveWords | undefined
        try {
          heard = await said.end(turn)
        } catch (e) {
          // A socket that could not be had again: the frames kept on the phone are the clip.
          if (!(e instanceof LiveError && e.status === 0)) {
            trouble(e instanceof Error ? e.message : String(e))
            return
          }
          ;[clip = null, ...more] = said.clips()
        }
        if (heard !== undefined) {
          const words = heard?.text.trim() ?? ''
          setHeard(words)
          if (!heard || !words) {
            setLight(askedRef.current.length > 0 ? 'choosing' : 'resting')
            return
          }
          await take(words, replyOver(socket, said.id, heard.text, turn))
          return
        }
      }
      if (!clip) {
        trouble('I did not hear anything. Tap to try again.')
        return
      }
      try {
        let words = ''
        if (early) {
          const out = await early
          if (out) words = (typeof out === 'string' ? out : out.transcript).trim()
        }
        if (!words) {
          if (session.words) {
            const out = await session.words(clip)
            words = (typeof out === 'string' ? out : out.transcript).trim()
            // A dump longer than one clip: the rest of it, in order.
            const after = await wordsOf(more, session.words)
            words = [words, after].filter(Boolean).join(' ')
          } else if (session.voice) {
            const out = await session.voice(clip, said?.id ?? clientId())
            words = out.transcript.trim()
          } else {
            trouble('Voice is not available right now. Type below instead.')
            return
          }
        }
        setHeard(words)
        if (!words) {
          setLight(askedRef.current.length > 0 ? 'choosing' : 'resting')
          return
        }
        await take(words, undefined, said?.id)
      } catch (e) {
        trouble(e instanceof Error ? e.message : String(e))
      }
    },
    [session, take, trouble],
  )

  const listen = useCallback(
    async (from?: Watcher) => {
      quietNow()
      const watcher = watching.current
      watching.current = null
      // One microphone at a time: a watcher not handed on lets go before listening opens it.
      if (watcher && watcher !== from) await watcher.stop()
      recording.current?.cancel()
      recording.current = null
      clearChoiceTimer()
      setNote('')
      setQuiet(false)
      setNeedsMicPrompt(false)
      earlyWords.current = null
      utterance.current?.cancel()
      const socket = live.current
      const said = socket
        ? streamed(socket, clientId(), (text) => {
            // Words that sound finished end the wait sooner, unless more was said meanwhile.
            if (soundsFinished(text)) recording.current?.settle()
          })
        : null
      utterance.current = said
      const mine = ++listens.current
      try {
        setLight('listening')
        const rec = await record(
          (value) => {
            if (mine === listens.current) wave.current?.level(value)
          },
          (clip) => {
            if (mine === listens.current) void onClip(clip)
          },
          (file) => {
            if (mine === listens.current && session.words) {
              const heard = session.words(file).catch(() => null)
              earlyWords.current = heard
              void heard.then((out) => {
                const text = typeof out === 'string' ? out : out?.transcript
                if (text && earlyWords.current === heard && soundsFinished(text)) {
                  recording.current?.settle()
                }
              })
            }
          },
          undefined,
          said
            ? { frame: said.frame, pause: said.peek, speech: said.speaking, stretch: said.pause }
            : undefined,
          from,
        )
        if (mine !== listens.current || !mounted.current) {
          rec.cancel()
          return
        }
        recording.current = rec
      } catch {
        if (mine !== listens.current) return
        recording.current = null
        said?.cancel()
        utterance.current = null
        trouble('The microphone is not available. Allow it in Settings, or type instead.')
      }
    },
    [clearChoiceTimer, onClip, quietNow, session, trouble],
  )
  listenRef.current = (from) => void listen(from)

  const allowAndListen = useCallback(async () => {
    const granted = await askMicrophone()
    if (!mounted.current) return
    if (granted) {
      setNeedsMicPrompt(false)
      void listen()
    } else {
      trouble('Microphone permission was denied. Type below instead.')
    }
  }, [listen, trouble])

  const press = () => {
    if (light === 'listening') recording.current?.finish()
    else if (light !== 'thinking') void listen()
  }

  const send = () => {
    const text = typed.trim()
    if (!text || light === 'thinking') return
    recording.current?.cancel()
    recording.current = null
    utterance.current?.cancel()
    utterance.current = null
    quietNow()
    setTyped('')
    if (otherFor) {
      const target = otherFor
      setOtherFor(null)
      setHeard(text)
      void answer(target, [], text)
    } else {
      void take(text)
    }
  }

  // Once, on arrival: load open cards, and start listening if the microphone is already allowed.
  // biome-ignore lint/correctness/useExhaustiveDependencies: listening starts on arrival only
  useEffect(() => {
    void warmVoices()
    mounted.current = true
    void loadCards()
    void (async () => {
      const socket = (await session.live?.().catch(() => null)) ?? null
      if (!mounted.current) return socket?.close()
      live.current = socket
      if (listenAtOnce || (await microphoneAllowed())) {
        if (mounted.current) void listen()
      } else if (mounted.current) {
        setNeedsMicPrompt(true)
      }
    })()
    return () => {
      mounted.current = false
      recording.current?.cancel()
      recording.current = null
      live.current?.close()
      live.current = null
      cut.current?.()
      cut.current = null
      speaking.current?.stop()
      speaking.current = null
      clearChoiceTimer()
    }
  }, [])

  // While Sakha speaks, talking over it stops it and listens, when this phone has that on (A-96).
  useEffect(() => {
    if (light !== 'speaking' || !session.bargeIn) return
    let gone = false
    let handedOn = false
    void (async () => {
      if (!(await session.bargeIn?.().catch(() => false)) || gone) return
      const watcher = await watchForSpeech((heard) => {
        if (gone) return
        gone = true
        handedOn = true
        watching.current = null // handed on to the listen, not stopped
        listenRef.current(heard)
      })
      if (!gone) watching.current = watcher
      else if (!handedOn) void watcher?.stop()
    })()
    return () => {
      gone = true
      const watcher = watching.current
      watching.current = null
      void watcher?.stop()
    }
  }, [light, session])

  const question = asked[0]
  const approval = pending[0]
  const deva = question ? DEVANAGARI.test(question.question) : false
  const replyDeva = DEVANAGARI.test(reply)
  const shown = words(reply)
  const current = shown.findLastIndex((w) => w.at <= wordSpan.from)
  const wordBoundary = wordSpan.to <= wordSpan.from

  return (
    <KeyboardAvoidingView behavior="padding" style={styles.root}>
      <StatusBar barStyle="light-content" backgroundColor={vh.ink} />
      <ScrollView
        style={styles.stage}
        contentContainerStyle={[
          styles.stageContent,
          !heard && !reply && !question && !approval && !needsMicPrompt
            ? styles.stageCentered
            : null,
        ]}
        keyboardShouldPersistTaps="handled"
      >
        {needsMicPrompt ? (
          <View style={styles.micCard} accessibilityLabel="Microphone permission">
            <Text style={styles.micTitle}>Talk to Sakha right away</Text>
            <Text style={styles.micBody}>
              Sakha listens when you open the app so you can speak without tapping first. Your audio
              is never stored.
            </Text>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Allow microphone"
              onPress={() => void allowAndListen()}
              style={styles.micButton}
            >
              <Text style={styles.micButtonText}>Allow microphone</Text>
            </Pressable>
          </View>
        ) : null}

        <View style={styles.words}>
          {heard ? (
            <View style={styles.heardWrap}>
              <Text testID="voice-transcript" style={styles.heard}>
                {heard}
              </Text>
            </View>
          ) : null}
          {reply ? (
            <Text testID="voice-reply" style={[styles.reply, replyDeva ? styles.replyDeva : null]}>
              {shown.map((w, i) => {
                const wordStyle =
                  light !== 'speaking'
                    ? styles.said
                    : wordBoundary
                      ? i < current
                        ? styles.said
                        : i === current
                          ? styles.now
                          : styles.ahead
                      : w.at < wordSpan.from
                        ? styles.said
                        : w.at < wordSpan.to
                          ? styles.now
                          : styles.ahead
                return (
                  <Text key={w.at} style={wordStyle}>
                    {w.word}
                  </Text>
                )
              })}
            </Text>
          ) : !heard && !question && !approval && !needsMicPrompt ? (
            <Text style={styles.hello}>What's on your mind?</Text>
          ) : null}
          {quiet ? (
            <Text style={styles.aside}>
              Not read aloud: this device has no voice for this language.
            </Text>
          ) : null}
        </View>

        {question ? (
          <View style={styles.choices} accessibilityLabel={`Question: ${question.header}`}>
            <Text style={styles.ask}>{question.question}</Text>
            <View style={styles.options}>
              {question.options.map((option, i) => {
                const isPicked = picked.includes(option)
                const num = deva ? (NUMERALS[i] ?? String(i + 1)) : String(i + 1)
                return (
                  <Pressable
                    key={option}
                    accessibilityRole="button"
                    accessibilityLabel={`${num} ${option}`}
                    accessibilityState={{ selected: isPicked }}
                    onPress={() => choose(question, option, CHOICE_TAPPED_MS)}
                    style={[styles.option, isPicked ? styles.optionPicked : null]}
                  >
                    <View style={[styles.num, isPicked ? styles.numPicked : null]}>
                      <Text style={[styles.numText, isPicked ? styles.numTextPicked : null]}>
                        {num}
                      </Text>
                    </View>
                    <Text style={styles.optionText}>{option}</Text>
                  </Pressable>
                )
              })}
            </View>
            <View style={styles.quietActions}>
              {question.multi && picked.length > 0 ? (
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel="Send these"
                  onPress={() => void answer(question, picked, null)}
                  style={styles.textBtn}
                >
                  <Text style={[styles.textBtnLabel, styles.strong]}>Send these</Text>
                </Pressable>
              ) : null}
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Something else"
                onPress={() => {
                  setOtherFor(question)
                  setTyping(true)
                }}
                style={styles.textBtn}
              >
                <Text style={styles.textBtnLabel}>Something else</Text>
              </Pressable>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Skip"
                onPress={() => void answer(question, [], null, true)}
                style={styles.textBtn}
              >
                <Text style={styles.textBtnLabel}>Skip</Text>
              </Pressable>
            </View>
          </View>
        ) : null}

        {approval && !question ? (
          <View
            style={[styles.approval, approval.tainted ? styles.approvalTainted : null]}
            accessibilityLabel={`Approve ${approval.tool.replaceAll('_', ' ')}`}
          >
            <Text style={styles.kicker}>This needs your OK</Text>
            <Text style={styles.what}>{asSentence(approval.reason)}</Text>
            <View style={styles.args}>
              {Object.entries(approval.args).map(([key, value]) => (
                <View key={key} style={styles.argRow}>
                  <Text style={styles.argKey}>{argLabel(key)}</Text>
                  <Text style={styles.argVal}>
                    {approval.names?.[key] ??
                      (typeof value === 'string' ? value : JSON.stringify(value))}
                  </Text>
                  {approval.provenance[key] === 'untrusted' ? (
                    <View style={styles.flag}>
                      <Text style={styles.flagText}>from words you did not write</Text>
                    </View>
                  ) : null}
                </View>
              ))}
            </View>
            <View style={styles.decide}>
              <HoldButton
                label="Approve"
                lit={approveLit}
                disabled={deciding}
                onHeld={() => void decide(approval, true)}
              />
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="No"
                disabled={deciding}
                onPress={() => void decide(approval, false)}
                style={styles.textBtn}
              >
                <Text style={styles.textBtnLabel}>No</Text>
              </Pressable>
            </View>
          </View>
        ) : null}
      </ScrollView>

      <View style={styles.dock}>
        <View style={styles.center}>
          <Wave
            ref={wave}
            state={light}
            label={PRESS[light]}
            onPress={press}
            style={styles.waveDock}
            canvasStyle={styles.canvasDock}
          />
          <Text
            testID="voice-state"
            accessibilityLiveRegion="polite"
            style={[styles.state, light === 'trouble' ? styles.stateTrouble : null]}
          >
            {light === 'trouble' ? note : LABELS[light]}
          </Text>
        </View>
        <View style={styles.controls}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={typing ? 'Hide the keyboard' : 'Type instead'}
            accessibilityState={{ expanded: typing }}
            onPress={() => setTyping((t) => !t)}
            style={[styles.side, typing ? styles.sideActive : null]}
          >
            <Icon name="keyboard" size={20} color={vh.muted} />
          </Pressable>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Conversation so far"
            onPress={() => onOpen('chat')}
            style={styles.side}
          >
            <Icon name="message" size={20} color={vh.muted} />
          </Pressable>
        </View>
      </View>

      {typing ? (
        <View style={styles.typeBar}>
          <TextInput
            autoFocus
            accessibilityLabel="Type to Sakha"
            placeholder={question ? 'Type your answer or anything else' : 'Type to Sakha'}
            placeholderTextColor={vh.ahead}
            value={typed}
            onChangeText={setTyped}
            onSubmitEditing={send}
            returnKeyType="send"
            style={styles.input}
          />
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Send"
            disabled={!typed.trim() || light === 'thinking'}
            onPress={send}
            style={[
              styles.sendBtn,
              !typed.trim() || light === 'thinking' ? styles.sendBtnDisabled : null,
            ]}
          >
            <Text style={styles.sendBtnText}>Send</Text>
          </Pressable>
        </View>
      ) : null}
    </KeyboardAvoidingView>
  )
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: vh.ink,
    paddingHorizontal: 16,
    paddingBottom: 12,
  },
  top: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
    paddingTop: 14,
    paddingBottom: 8,
  },
  brand: {
    fontSize: 19,
    color: vh.warmText,
    fontWeight: '600',
  },
  nav: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'flex-end',
    gap: 2,
  },
  navLink: {
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: 999,
    minHeight: 40,
    justifyContent: 'center',
  },
  navText: {
    color: vh.muted,
    fontSize: 12.5,
    letterSpacing: 1,
    textTransform: 'uppercase',
  },
  stage: {
    flex: 1,
  },
  stageContent: {
    flexGrow: 1,
    justifyContent: 'flex-end',
    paddingVertical: 16,
    gap: 22,
  },
  stageCentered: {
    justifyContent: 'center',
    alignItems: 'center',
  },
  micCard: {
    padding: 18,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: vh.lineStrong,
    backgroundColor: vh.inkRaised,
    gap: 10,
  },
  micTitle: {
    color: vh.warmText,
    fontSize: 18,
    fontWeight: '600',
  },
  micBody: {
    color: vh.muted,
    fontSize: 15,
    lineHeight: 22,
  },
  micButton: {
    alignSelf: 'flex-start',
    backgroundColor: vh.gold,
    paddingHorizontal: 18,
    paddingVertical: 10,
    borderRadius: 999,
    minHeight: 44,
    justifyContent: 'center',
  },
  micButtonText: {
    color: vh.ink,
    fontSize: 15,
    fontWeight: '600',
  },
  words: {
    gap: 14,
  },
  heardWrap: {
    paddingLeft: 12,
    borderLeftWidth: 2,
    borderLeftColor: vh.lineStrong,
  },
  heard: {
    color: vh.muted,
    fontSize: 15.5,
    lineHeight: 23,
  },
  hello: {
    color: vh.ahead,
    fontSize: 26,
    lineHeight: 38,
    textAlign: 'center',
  },
  reply: {
    fontSize: 26,
    lineHeight: 38,
    color: vh.text,
  },
  replyDeva: {
    lineHeight: 42,
    paddingVertical: 4,
  },
  said: {
    color: vh.text,
  },
  now: {
    color: vh.warmText,
    fontWeight: '600',
  },
  ahead: {
    color: vh.ahead,
  },
  aside: {
    color: vh.muted,
    fontSize: 13,
  },
  choices: {
    gap: 12,
  },
  ask: {
    color: vh.muted,
    fontSize: 15,
  },
  options: {
    gap: 10,
  },
  option: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
    minHeight: 60,
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderWidth: 1,
    borderColor: vh.line,
    borderRadius: 18,
    backgroundColor: vh.cardBg,
  },
  optionPicked: {
    borderColor: vh.gold,
    backgroundColor: vh.goldSoft,
  },
  num: {
    width: 32,
    height: 32,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: vh.lineStrong,
    alignItems: 'center',
    justifyContent: 'center',
  },
  numPicked: {
    backgroundColor: vh.gold,
    borderColor: vh.gold,
  },
  numText: {
    color: vh.gold,
    fontSize: 15,
    fontWeight: '600',
  },
  numTextPicked: {
    color: vh.ink,
  },
  optionText: {
    flex: 1,
    color: vh.text,
    fontSize: 17,
    lineHeight: 24,
  },
  quietActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 4,
    marginTop: 4,
  },
  textBtn: {
    minHeight: 44,
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 999,
    justifyContent: 'center',
  },
  textBtnLabel: {
    color: vh.muted,
    fontSize: 15,
  },
  strong: {
    color: vh.gold,
    fontWeight: '600',
  },
  approval: {
    padding: 18,
    borderWidth: 1,
    borderColor: vh.lineStrong,
    borderRadius: 22,
    backgroundColor: vh.cardBg,
    gap: 10,
  },
  approvalTainted: {
    borderColor: vh.amber,
  },
  kicker: {
    color: vh.gold,
    fontSize: 12,
    letterSpacing: 1.2,
    textTransform: 'uppercase',
  },
  what: {
    color: vh.text,
    fontSize: 19,
    lineHeight: 28,
  },
  args: {
    gap: 6,
    marginVertical: 4,
  },
  argRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: 8,
  },
  argKey: {
    color: vh.muted,
    fontSize: 14,
  },
  argVal: {
    color: vh.text,
    fontSize: 14,
  },
  flag: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 999,
    backgroundColor: vh.amberSoft,
  },
  flagText: {
    color: vh.amber,
    fontSize: 12,
  },
  decide: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginTop: 4,
  },
  dock: {
    paddingTop: 4,
    gap: 8,
  },
  center: {
    width: '100%',
    alignItems: 'center',
  },
  waveDock: {
    width: '100%',
    height: 148,
    borderRadius: 74,
  },
  canvasDock: {
    width: '100%',
    height: 132,
  },
  controls: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 8,
  },
  side: {
    width: 52,
    height: 52,
    borderRadius: 26,
    borderWidth: 1,
    borderColor: vh.line,
    backgroundColor: vh.cardBg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sideActive: {
    borderColor: vh.lineStrong,
  },
  sideIcon: {
    color: vh.muted,
    fontSize: 20,
  },
  state: {
    minHeight: 22,
    marginTop: 2,
    color: vh.muted,
    fontSize: 13,
    letterSpacing: 1,
    textAlign: 'center',
    textTransform: 'uppercase',
  },
  stateTrouble: {
    letterSpacing: 0,
    textTransform: 'none',
    fontSize: 14,
    color: vh.text,
  },
  typeBar: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingTop: 12,
  },
  input: {
    flex: 1,
    minHeight: 50,
    paddingHorizontal: 18,
    borderWidth: 1,
    borderColor: vh.lineStrong,
    borderRadius: 999,
    backgroundColor: vh.inkRaised,
    color: vh.text,
    fontSize: 16,
  },
  sendBtn: {
    minWidth: 76,
    minHeight: 50,
    paddingHorizontal: 18,
    borderRadius: 999,
    backgroundColor: vh.gold,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sendBtnDisabled: {
    opacity: 0.4,
  },
  sendBtnText: {
    color: vh.ink,
    fontSize: 16,
    fontWeight: '600',
  },
})
