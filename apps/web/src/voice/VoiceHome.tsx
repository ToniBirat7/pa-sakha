import {
  argLabel,
  asSentence,
  cloudSpeech,
  cloudStream,
  decisionText,
  hearWords,
  isSpokenApprovalYes,
  LiveError,
  LiveVoice,
  parseSpokenChoice,
  plainText,
  readAlong,
  readReply,
  soundsFinished,
  spokenTurnText,
  type VoiceClock,
  voiceClock,
  watchTurn,
} from '@pa-sakha/ts-core'
import { type FormEvent, useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, api, clientId, errorText, must, type Schemas, sendOnce, zone } from '../api'
import { Link } from '../router'
import { HoldButton } from './Hold'
import { type Clip, microphoneAllowed, type Recording, record } from './listen'
import { type Cloud, openVoice, type Speaking, speak, warmVoices } from './speak'
import { type LightState, Wave, type WaveHandle } from './Wave'
import './voice.css'

type Card = Schemas['ActionCard']
type Asked = Schemas['QuestionCard']
type Turn = Schemas['TurnOut']
/** Where a reply comes from: the stream route, or the live socket's turn. It gets the reply
 * written so far each time more of it comes. */
type Source = (show: (written: string) => void) => Promise<Turn | null>
type Utterance = ReturnType<LiveVoice['begin']>

/** The live socket for spoken turns (docs/architecture/live-voice.md), while it is tried: on
 * when this browser has `pa-sakha-live` set to `on`, until its timings are compared with the
 * clip's (report 43, step 1). */
export const LIVE_KEY = 'pa-sakha-live'

function liveWanted(): boolean {
  try {
    return localStorage.getItem(LIVE_KEY) === 'on'
  } catch {
    return false
  }
}

function openLiveVoice(): LiveVoice {
  const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws'
  return new LiveVoice({
    url: `${scheme}://${window.location.host}/v1/voice/live`,
    timezone: zone,
    open: (url) => new WebSocket(url),
    // Reading who is signed in refreshes an expired cookie; the socket cannot.
    refresh: async () => {
      await must(api.GET('/v1/me'))
    },
  })
}

/** A reply as the socket writes it: each piece added to what was shown, a restart clearing it. */
function written(
  reply: (onText: (add: string) => void, onRestart: () => void) => Promise<Turn>,
): Source {
  return (show) => {
    let so = ''
    return reply(
      (add) => {
        so += add
        show(so)
      },
      () => {
        so = ''
        show('')
      },
    )
  }
}

/** The server's voice (Gemini under A-92, or one that keeps nothing); without one the device
 * voice speaks. A sentence the person waits on is streamed as it is made (report 43, step 4). */
const cloud: Cloud = (text, signal, waiting) =>
  (waiting ? cloudStream : cloudSpeech)(api, text, signal)

/** Today and Chat load again when a voice turn has changed something. */
export const VOICE_UPDATED = 'pa-sakha:voice-updated'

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

// After 20 s of talking (a brain dump), pauses no longer end the turn: say how it ends.
const LONG_LABEL = "Take your time. Tap when you're done."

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

/** Whether Chrome will let the page speak: it refuses until the person has tapped it once. */
function maySpeak(): boolean {
  const activation = (navigator as Navigator & { userActivation?: { hasBeenActive: boolean } })
    .userActivation
  return activation ? activation.hasBeenActive : true
}

/** The voice home (ADR 0035, docs/product/design-system.md): the listening wave, the words of
 * the current exchange, and any choice or approval, answered by voice, tap or typing. */
export function VoiceHome({ listenAtOnce }: { listenAtOnce: boolean }) {
  const [light, setLight] = useState<LightState>('resting')
  const [note, setNote] = useState('')
  const [heard, setHeard] = useState('')
  const [reply, setReply] = useState('')
  const [wordAt, setWordAt] = useState(Number.POSITIVE_INFINITY)
  const [quiet, setQuiet] = useState(false)
  // The person has talked long enough that this is a dump: only a long quiet or a tap ends it.
  const [long, setLong] = useState(false)
  const [asked, setAsked] = useState<Asked[]>([])
  const [pending, setPending] = useState<Card[]>([])
  const [picked, setPicked] = useState<string[]>([])
  const [approveLit, setApproveLit] = useState(false)
  const [deciding, setDeciding] = useState(false)
  const [typing, setTyping] = useState(false)
  const [typed, setTyped] = useState('')
  // "Something else": what is typed next answers the question in the person's own words.
  const [otherFor, setOtherFor] = useState<Asked | null>(null)

  const wave = useRef<WaveHandle>(null)
  const typedField = useRef<HTMLInputElement>(null)
  const recording = useRef<Recording | null>(null)
  const listens = useRef(0)
  // The words of the clip so far, asked for at the first pause; used if nothing follows it.
  const earlyWords = useRef<Promise<Schemas['WordsOut'] | null> | null>(null)
  const speaking = useRef<Speaking | null>(null)
  // The last spoken turn's stages (report 43, step 1), sent when it ends or is cut off.
  const clock = useRef<VoiceClock | null>(null)
  const live = useRef<LiveVoice | null>(null)
  // The utterance the live socket is being sent, with its message id.
  const utterance = useRef<{ id: string; said: Utterance } | null>(null)
  const choiceTimer = useRef(0)
  const holdRef = useRef<HTMLButtonElement>(null)
  const askedRef = useRef<Asked[]>([])
  const pendingRef = useRef<Card[]>([])
  askedRef.current = asked
  pendingRef.current = pending
  // Set below; lets the end of speech start listening for a choice without a cycle of hooks.
  const listenRef = useRef<() => void>(() => {})

  const sendTimings = useCallback(() => {
    clock.current?.send(api)
    clock.current = null
  }, [])

  const quietNow = useCallback(() => {
    speaking.current?.stop()
    speaking.current = null
    setWordAt(Number.POSITIVE_INFINITY)
  }, [])

  const loadCards = useCallback(async () => {
    try {
      const [cards, questions] = await Promise.all([
        must(api.GET('/v1/approvals')),
        must(api.GET('/v1/questions')),
      ])
      setPending(cards)
      setAsked(questions)
      return { cards, questions }
    } catch {
      return { cards: pendingRef.current, questions: askedRef.current }
    }
  }, [])

  const trouble = useCallback((message: string) => {
    setNote(message)
    setLight('trouble')
  }, [])

  /** Says `text` and shows it word by word; then waits for a choice, listening for it, or
   * rests. */
  /** `own`: the reply holds no provider's data; one that read the calendar is said by the
   * browser's own voice, never by one that trains (report 47). */
  const say = useCallback(
    (text: string, readout: string, afterwards: 'listen' | 'rest', own = true) => {
      setReply(text)
      quietNow()
      const done = () => {
        speaking.current = null
        setWordAt(Number.POSITIVE_INFINITY)
        if (afterwards === 'listen') listenRef.current()
        else setLight(askedRef.current.length > 0 ? 'choosing' : 'resting')
      }
      const voice =
        readout.trim() && maySpeak()
          ? speak(readout, setWordWithBeat, done, own ? cloud : undefined)
          : null
      function setWordWithBeat(at: number) {
        if (at < text.length) setWordAt(at)
        wave.current?.beat()
      }
      setQuiet(!voice && readout.trim() !== '')
      if (!voice) {
        setLight(askedRef.current.length > 0 ? 'choosing' : 'resting')
        return
      }
      speaking.current = voice
      setWordAt(0)
      setLight('speaking')
    },
    [quietNow],
  )

  const present = useCallback(
    async (turn: Turn | null | undefined) => {
      const text = turn?.reply ?? ''
      const { cards, questions } = await loadCards()
      window.dispatchEvent(new Event(VOICE_UPDATED))
      setPicked([])
      setApproveLit(false)
      // After a question is read out, listen for the answer: no tap needed.
      const q = questions[0]
      const then = q && !q.multi ? 'listen' : 'rest'
      say(text, spokenTurnText(text, questions, cards), then, !turn?.provider_data)
    },
    [loadCards, say],
  )

  const answer = useCallback(
    async (card: Asked, chosen: string[], other: string | null, skip = false) => {
      quietNow()
      setLight('thinking')
      setNote('')
      try {
        const body = { answers: [{ id: card.id, chosen, other, skip }], timezone: zone }
        const res = await must(api.POST('/v1/questions/answers', { body }))
        await present(res.turn)
      } catch (e) {
        trouble(errorText(e))
      }
    },
    [present, quietNow, trouble],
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
      window.clearTimeout(choiceTimer.current)
      setPicked([option])
      choiceTimer.current = window.setTimeout(() => void answer(card, [option], null), shownMs)
    },
    [answer],
  )

  const decide = useCallback(
    async (card: Card, approve: boolean) => {
      if (deciding) return
      quietNow()
      setDeciding(true)
      setNote('')
      try {
        const params = { path: { approval_id: card.id } }
        const outcome = await must(
          api.POST('/v1/approvals/{approval_id}', { params, body: { approve, timezone: zone } }),
        )
        setApproveLit(false)
        await loadCards()
        window.dispatchEvent(new Event(VOICE_UPDATED))
        const said = decisionText(outcome.status, approve)
        say(said, said, 'rest')
      } catch (e) {
        trouble(errorText(e))
      } finally {
        setDeciding(false)
      }
    },
    [deciding, loadCards, quietNow, say, trouble],
  )

  /** A message as a streamed turn: each sentence is said as soon as it is written (report 36,
   * step 1), and the cards it leaves are read out after the reply. */
  const chat = useCallback(
    async (text: string, timing?: VoiceClock, source?: Source) => {
      quietNow()
      setLight('thinking')
      setReply('')
      setQuiet(false)
      let then: 'listen' | 'rest' = 'rest'
      let shown = ''
      // A reply that read the calendar is shown only whole (`provider_data`) and said by the
      // browser's own voice, never by one that trains (report 47).
      let theirs = false
      const asked: Cloud = (said, signal, waiting) =>
        theirs ? Promise.resolve({ audio: null, off: true }) : cloud(said, signal, waiting)
      const rest = () => setLight(askedRef.current.length > 0 ? 'choosing' : 'resting')
      const voice = maySpeak()
        ? openVoice(
            (at) => {
              timing?.mark('sounded_ms')
              if (at < shown.length) setWordAt(at)
              wave.current?.beat()
            },
            () => {
              timing?.mark('total_ms')
              timing?.send(api)
              speaking.current = null
              setWordAt(Number.POSITIVE_INFINITY)
              if (then === 'listen') listenRef.current()
              else rest()
            },
            () => setQuiet(true),
            asked,
          )
        : null
      speaking.current = voice
      const aloud = readAlong(
        (sentence) => {
          if (!voice) return
          voice.add(sentence)
          setLight('speaking')
        },
        () => voice?.hush(),
      )
      const show = (written: string) => {
        if (written.trim()) timing?.mark('written_ms')
        shown = written
        setReply(written)
        aloud.show(plainText(readReply(written, false)))
      }
      try {
        const turn = source
          ? await source(show)
          : await sendOnce(
              async (id) => {
                // Every reply here is read aloud, typed or said: Sakha keeps it short (`spoken`).
                const body = { text, timezone: zone, id, spoken: true }
                const stream = await must(api.POST('/v1/chat/stream', { body, parseAs: 'stream' }))
                if (!stream) throw new ApiError(502, 'Something went wrong. Try again.')
                return watchTurn(stream, show)
              },
              800,
              clientId(),
            )
        if (!turn) {
          voice?.stop()
          timing?.send(api)
          return trouble('Sakha has not answered yet. The answer will appear in Chat.')
        }
        const { cards, questions } = await loadCards()
        window.dispatchEvent(new Event(VOICE_UPDATED))
        setPicked([])
        setApproveLit(false)
        theirs = Boolean(turn.provider_data)
        show(turn.reply)
        aloud.end(plainText(readReply(turn.reply)))
        // After a question is read out, listen for the answer: no tap needed.
        const q = questions[0]
        then = q && !q.multi ? 'listen' : 'rest'
        const cardsAloud = spokenTurnText('', questions, cards)
        if (cardsAloud) voice?.add({ text: cardsAloud, at: turn.reply.length })
        if (voice) voice.close()
        else {
          timing?.mark('total_ms')
          timing?.send(api)
          setQuiet(turn.reply.trim() !== '' && maySpeak())
          rest()
        }
      } catch (e) {
        voice?.stop()
        timing?.send(api)
        speaking.current = null
        setTyped((now) => now || text)
        trouble(errorText(e))
      }
    },
    [loadCards, quietNow, trouble],
  )

  /** Words said or typed: a choice on the open card, a yes to an approval (which only lights
   * the hold button, ADR 0010), or a new message. */
  const take = useCallback(
    async (text: string, timing?: VoiceClock, source?: Source, choice?: string | null) => {
      setHeard(text)
      setNote('')
      const question = askedRef.current[0]
      // The server's reading of the words first (step 2.3), the browser's when it gave none.
      const option = question ? (choice ?? parseSpokenChoice(text, question.options)) : null
      if (question && option) {
        timing?.send(api)
        choose(question, option)
        setLight('choosing')
        return
      }
      if (pendingRef.current[0] && isSpokenApprovalYes(text)) {
        timing?.send(api)
        setApproveLit(true)
        holdRef.current?.focus()
        say('Hold the button to approve.', 'Hold the button to approve.', 'rest')
        return
      }
      await chat(text, timing, source)
    },
    [chat, choose, say],
  )

  // The words come back first and show at once: a spoken choice answers an open card without
  // also being a chat message, and anything else streams its turn.
  const onClip = useCallback(
    async ({ blob, heardSpeech, sameAsEarly }: Clip) => {
      recording.current = null
      const early = sameAsEarly ? earlyWords.current : null
      earlyWords.current = null
      const streamed = utterance.current
      utterance.current = null
      if (!heardSpeech) {
        streamed?.said.cancel()
        return trouble('I did not hear anything. Tap to try again.')
      }
      sendTimings()
      const timing = voiceClock('web')
      clock.current = timing
      setLight('thinking')
      const socket = live.current
      if (streamed && socket) {
        // With no card open the words take their turn on the server at once; with one, they
        // may be a choice, so only the words come back.
        const turn = !askedRef.current[0] && !pendingRef.current[0]
        const { id, said } = streamed
        try {
          timing.over('socket')
          const words = await said.end(turn)
          timing.mark('heard_ms')
          if (!words) return trouble('I did not hear anything. Tap to try again.')
          const source = turn
            ? written((onText, onRestart) => socket.answer(id, words.text, onText, onRestart))
            : written((onText, onRestart) => socket.say(id, words.text, onText, onRestart))
          return await take(words.text, timing, source)
        } catch (e) {
          // A socket that could not be had again: the clip, recorded beside it, is heard.
          if (!(e instanceof LiveError && e.status === 0)) return trouble(errorText(e))
          timing.over('clip')
        }
      }
      try {
        const out = (await early) ?? (await must(hearWords(api, blob, askedRef.current[0]?.id)))
        timing.mark('heard_ms')
        await take(out.transcript, timing, undefined, out.choice)
      } catch (e) {
        trouble(errorText(e))
      }
    },
    [sendTimings, take, trouble],
  )

  const listen = useCallback(async () => {
    sendTimings()
    quietNow()
    recording.current?.cancel()
    recording.current = null
    window.clearTimeout(choiceTimer.current)
    setNote('')
    setQuiet(false)
    setLong(false)
    // Starting the microphone takes a moment: a second start meanwhile (a double tap, or React
    // mounting the page twice in development) must not leave two recordings running.
    const mine = ++listens.current
    try {
      setLight('listening')
      earlyWords.current = null
      utterance.current?.said.cancel()
      const socket = live.current
      const id = clientId()
      const said = socket
        ? socket.begin(id, (text) => {
            // Words that sound finished end the wait sooner, unless more was said meanwhile.
            if (soundsFinished(text)) recording.current?.settle()
          })
        : null
      utterance.current = said ? { id, said } : null
      const started = await record(
        (value) => {
          if (mine === listens.current) wave.current?.level(value)
        },
        (clip) => void onClip(clip),
        (blob) => {
          if (said) return said.peek()
          const heard = must(hearWords(api, blob, askedRef.current[0]?.id)).catch(() => null)
          earlyWords.current = heard
          // Words that sound finished end the wait sooner, unless more was said meanwhile.
          void heard.then((out) => {
            if (out && earlyWords.current === heard && soundsFinished(out.transcript))
              recording.current?.settle()
          })
        },
        () => {
          if (mine === listens.current) setLong(true)
        },
        said ? (pcm) => said.frame(pcm) : undefined,
        () => said?.speaking(),
        () => said?.pause(),
      )
      if (mine !== listens.current) return started.cancel()
      recording.current = started
    } catch {
      if (mine !== listens.current) return
      recording.current = null
      trouble('The microphone is not available. Allow it for this site, or type instead.')
    }
  }, [onClip, quietNow, sendTimings, trouble])
  listenRef.current = () => void listen()

  const press = () => {
    if (light === 'listening') recording.current?.finish()
    else if (light !== 'thinking') void listen()
  }

  const send = (event: FormEvent) => {
    event.preventDefault()
    const text = typed.trim()
    if (!text || light === 'thinking') return
    recording.current?.cancel()
    recording.current = null
    quietNow()
    setTyped('')
    if (otherFor) {
      setOtherFor(null)
      setHeard(text)
      void answer(otherFor, [], text)
    } else void take(text)
  }

  // Once, on arrival: the voices warmed, the cards loaded, and listening started if it may.
  // biome-ignore lint/correctness/useExhaustiveDependencies: listening starts on arrival only
  useEffect(() => {
    warmVoices()
    if (liveWanted()) live.current = openLiveVoice()
    void loadCards()
    let current = true
    void (async () => {
      if (listenAtOnce || (await microphoneAllowed())) {
        if (current) void listen()
      }
    })()
    return () => {
      current = false
      listens.current += 1 // a listen still opening the microphone stops when it opens
      clock.current?.send(api)
      live.current?.close()
      live.current = null
      recording.current?.cancel()
      speaking.current?.stop()
      window.clearTimeout(choiceTimer.current)
    }
  }, [])

  // The digits pick the open question's numbered choices, as saying the number does.
  const question = asked[0]
  useEffect(() => {
    if (!question) return
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.altKey || e.ctrlKey || e.metaKey) return
      const target = e.target as HTMLElement | null
      if (target?.closest('input, textarea, [contenteditable="true"]')) return
      const option = /^[1-9]$/.test(e.key) ? question.options[Number(e.key) - 1] : undefined
      if (option === undefined) return
      e.preventDefault()
      choose(question, option, CHOICE_TAPPED_MS)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [question, choose])

  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key !== 'Escape') return
      recording.current?.cancel()
      recording.current = null
      quietNow()
      setLight(askedRef.current.length > 0 ? 'choosing' : 'resting')
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [quietNow])

  const approval = pending[0]
  const deva = question ? DEVANAGARI.test(question.question) : false
  const shown = words(reply)
  const current = shown.findLastIndex((w) => w.at <= wordAt)

  return (
    <div className="vh" data-light={light}>
      <div className="vh-stage">
        <h1 className="app-visually-hidden">Talk to Sakha</h1>
        {/* Not a live region: the reply grows as it is written and Sakha says it aloud, so a
            screen reader read each piece over the voice. The state above is still announced. */}
        <section className="vh-words">
          {heard ? (
            <p className="vh-heard" data-testid="voice-transcript">
              {heard}
            </p>
          ) : null}
          {reply ? (
            <p
              className="vh-reply"
              lang={DEVANAGARI.test(reply) ? 'ne' : undefined}
              data-testid="voice-reply"
            >
              {shown.map((w, i) => (
                <span
                  key={w.at}
                  className={
                    light !== 'speaking' || i < current
                      ? 'vh-said'
                      : i === current
                        ? 'vh-now'
                        : 'vh-ahead'
                  }
                >
                  {w.word}
                </span>
              ))}
            </p>
          ) : heard ? null : (
            <p className="vh-hello">What's on your mind?</p>
          )}
          {quiet ? (
            <p className="vh-aside">
              {maySpeak()
                ? 'Not read aloud: this device has no voice for this language.'
                : 'Tap the wave once so Sakha can speak.'}
            </p>
          ) : null}
        </section>

        {question ? (
          <section className="vh-choices" aria-label={`Question: ${question.header}`}>
            <p className="vh-ask">{question.question}</p>
            <ol className="vh-options">
              {question.options.map((option, i) => (
                <li key={option}>
                  <button
                    type="button"
                    className={`vh-option${picked.includes(option) ? ' vh-picked' : ''}`}
                    aria-pressed={picked.includes(option)}
                    onClick={() => choose(question, option, CHOICE_TAPPED_MS)}
                  >
                    <span className="vh-num" aria-hidden="true">
                      {deva ? NUMERALS[i] : i + 1}
                    </span>
                    <span>{option}</span>
                  </button>
                </li>
              ))}
            </ol>
            <div className="vh-quiet-actions">
              {question.multi && picked.length > 0 ? (
                <button
                  type="button"
                  className="vh-text-btn vh-strong"
                  onClick={() => void answer(question, picked, null)}
                >
                  Send these
                </button>
              ) : null}
              <button
                type="button"
                className="vh-text-btn"
                onClick={() => {
                  setOtherFor(question)
                  setTyping(true)
                  typedField.current?.focus() // already open: autoFocus will not run again
                }}
              >
                Something else
              </button>
              <button
                type="button"
                className="vh-text-btn"
                onClick={() => void answer(question, [], null, true)}
              >
                Skip
              </button>
            </div>
          </section>
        ) : null}

        {approval && !question ? (
          <section
            className={`vh-approval${approval.tainted ? ' vh-tainted' : ''}`}
            aria-label={`Approve ${approval.tool.replaceAll('_', ' ')}`}
          >
            <p className="vh-kicker">This needs your OK</p>
            <p className="vh-what">{asSentence(approval.reason)}</p>
            <dl className="vh-args">
              {Object.entries(approval.args).map(([key, value]) => (
                <div key={key}>
                  <dt>{argLabel(key)}</dt>
                  <dd>
                    {approval.names?.[key] ??
                      (typeof value === 'string' ? value : JSON.stringify(value))}
                    {approval.provenance[key] === 'untrusted' ? (
                      <span className="vh-flag">from words you did not write</span>
                    ) : null}
                  </dd>
                </div>
              ))}
            </dl>
            <div className="vh-decide">
              <HoldButton
                ref={holdRef}
                label="Approve"
                lit={approveLit}
                disabled={deciding}
                onHeld={() => void decide(approval, true)}
              />
              <button
                type="button"
                className="vh-text-btn"
                disabled={deciding}
                aria-label={`No, do not ${approval.tool.replaceAll('_', ' ')}`}
                onClick={() => void decide(approval, false)}
              >
                No
              </button>
            </div>
          </section>
        ) : null}
      </div>

      <div className="vh-dock">
        <button
          type="button"
          className="vh-side"
          aria-label={typing ? 'Hide the keyboard' : 'Type instead'}
          aria-expanded={typing}
          onClick={() => setTyping((t) => !t)}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="2.5" y="6" width="19" height="12" rx="2.5" />
            <path d="M6 10h.01M9.5 10h.01M13 10h.01M16.5 10h.01M7.5 14h9" />
          </svg>
        </button>
        <div className="vh-center">
          <Wave ref={wave} state={light} label={PRESS[light]} onPress={press} />
          <p className="vh-state" role="status">
            {light === 'trouble'
              ? note
              : light === 'listening' && long
                ? LONG_LABEL
                : LABELS[light]}
          </p>
        </div>
        <Link to="/" className="vh-side" aria-label="Conversation so far">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 5.5h16v10H9l-5 4z" />
            <path d="M8 9.5h8M8 12.5h5" />
          </svg>
        </Link>
      </div>

      {typing ? (
        <form className="vh-type" onSubmit={send}>
          <input
            ref={typedField}
            // biome-ignore lint/a11y/noAutofocus: the person asked for the keyboard
            autoFocus
            aria-label="Type to Sakha"
            name="message"
            autoComplete="off"
            placeholder={question ? 'Type your answer or anything else…' : 'Type to Sakha…'}
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
          />
          <button type="submit" disabled={!typed.trim() || light === 'thinking'}>
            Send
          </button>
        </form>
      ) : null}
    </div>
  )
}
