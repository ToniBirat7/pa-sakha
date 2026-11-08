import {
  awaitsReply,
  CHAT_PAGE,
  type CloudSaid,
  clientId,
  type DeviceFile,
  dayDivider,
  decisionText,
  heardUpTo,
  keepLooking,
  LiveError,
  type LiveVoice,
  type LiveWords,
  parseSpokenChoice,
  plainText,
  readAlong,
  readReply,
  reportConsent,
  reportReasons,
  type Schemas,
  taskFor,
  type VoiceClock,
  voiceClock,
  waitingLine,
  withEarlier,
  workLine,
} from '@pa-sakha/ts-core'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AppState,
  Clipboard,
  Modal,
  Pressable,
  ScrollView,
  Switch,
  Text,
  TextInput,
  View,
} from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { AccentFill, Breathing } from './Backdrop'
import { ApprovalCard, Button, QuestionCard, type Spoken } from './components'
import { Icon } from './Icon'
import { MessageRow, type RowActions } from './MessageRow'
import { LinkSheet, ReplyText } from './ReplyText'
import { Sources } from './Sources'
import type { Session } from './session'
import { useTheme } from './theme'
import { LivePill } from './voice/LivePill'
import { type Clip, type Recording, record } from './voice/listen'
import { replyOver, type Source, type Streamed, wordsOf } from './voice/live'
import { openVoice, type Speaking, speak } from './voice/speak'
import { TalkPill, type TalkSession } from './voice/TalkPill'
import type { LightState } from './voice/Wave'

export type ChatSession = Pick<
  Session,
  | 'conversation'
  | 'say'
  | 'approvals'
  | 'decide'
  | 'questions'
  | 'tasks'
  | 'answer'
  | 'debugSharing'
  | 'reportReply'
  | 'withdrawReplyReport'
  | 'correct'
  | 'deleteFact'
> & {
  cloudSpeech?: (text: string, signal?: AbortSignal, waiting?: boolean) => Promise<CloudSaid>
  words?: (file: DeviceFile, questionId?: string) => Promise<Schemas['WordsOut']>
  voice?: (file: DeviceFile, id?: string) => Promise<Schemas['VoiceOut']>
  timings?: (clock: VoiceClock) => void
  /** How much of a spoken reply was heard before it was talked over or stopped (V15). */
  heard?: (saidId: string, said: string) => Promise<void>
  /** The live voice socket when this phone has it on, else null (`Session.live`). */
  live?: () => Promise<LiveVoice | null>
  /** Talk through the Live front, unless this phone turned it off (`Session.talk`, A-99). */
  talk?: TalkSession['talk']
  talkAudio?: TalkSession['talkAudio']
  /** Whether talking over Sakha stops it on this phone (`Session.bargeIn`, A-96). */
  bargeIn?: () => Promise<boolean>
  today?: () => Promise<{
    rituals: Schemas['RitualOut'][]
    items: Schemas['ItemOut'][]
    events: Schemas['CalendarEventOut'][]
  }>
  pick?: () => Promise<DeviceFile | null>
  keep?: (file: DeviceFile, mine: boolean) => Promise<Schemas['StoredOut']>
  keepLink?: (url: string) => Promise<Schemas['StoredOut']>
}

type ReportReason = Schemas['ReportIn']['reason']

function useInFront(): boolean {
  const [active, setActive] = useState(AppState.currentState !== 'background')
  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => setActive(state === 'active'))
    return () => sub.remove()
  }, [])
  return active
}

const NONE: Schemas['CitationOut'][] = []
// Within this of the foot, the conversation follows what is added.
const AT_FOOT_PX = 120
/** How long a choice said in Live is lit on its card before it is sent (as the web's). */
export const CHOICE_SHOWN_MS = 800
/** Shown under the pill when a sentence had no voice, in the cloud or on this phone. */
export const UNVOICED = 'Voice unavailable, reading on screen.'
const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

/** The list held, if the one just fetched says the same: a look every few seconds while a
 * reply is owed then draws nothing. */
function same<T>(held: T[], fetched: T[]): T[] {
  return held.length === fetched.length && JSON.stringify(held) === JSON.stringify(fetched)
    ? held
    : fetched
}

function greetingText(): string {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
}

/** Ask Sakha anything: the conversation, actions waiting for approval, and a composer. */
export function Chat({
  session,
  onOpenMenu,
  onOpenToday,
  initialLive = false,
  liveWaitsForTap = false,
}: {
  session: ChatSession
  onOpenMenu?: () => void
  onOpenToday?: () => void
  initialLive?: boolean
  /** Live opened with the app waits for a tap before it listens (A-93). */
  liveWaitsForTap?: boolean
}) {
  const { color, font, radius, space } = useTheme()
  const insets = useSafeAreaInsets()
  const [messages, setMessages] = useState<Schemas['MessageOut'][]>([])
  const [cards, setCards] = useState<Schemas['ActionCard'][]>([])
  const [asked, setAsked] = useState<Schemas['QuestionCard'][]>([])
  // The work Sakha does beside the conversation, for the line under a message a task answers.
  const [tasks, setTasks] = useState<Schemas['TaskOut'][]>([])
  // What Live hears is matched against the card open when the words come, not when the
  // listening began.
  const askedRef = useRef(asked)
  askedRef.current = asked
  // A choice said in Live: lit on its card, then sent after `CHOICE_SHOWN_MS`.
  const [spoken, setSpoken] = useState<(Spoken & { card: string }) | null>(null)
  const choiceTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [more, setMore] = useState<boolean | null>(null)
  const reading = useRef(false)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState('')
  const [writing, setWriting] = useState('')
  // The address of a link in a reply that was tapped, shown before it opens.
  const [opening, setOpening] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [reported, setReported] = useState<string[]>([])
  const [reporting, setReporting] = useState<string | null>(null)
  const [sources, setSources] = useState<Schemas['CitationOut'][] | null>(null)
  const [reason, setReason] = useState<ReportReason | ''>('')
  const [note, setNote] = useState('')
  const [reportBusy, setReportBusy] = useState(false)
  const [reportError, setReportError] = useState('')
  const [reportStatus, setReportStatus] = useState('')
  const [disclosure, setDisclosure] = useState('')
  const [citations, setCitations] = useState<Schemas['CitationOut'][]>([])
  const [todaySummary, setTodaySummary] = useState('')
  const [todayOpenCount, setTodayOpenCount] = useState(0)
  const [showTimeId, setShowTimeId] = useState<string | null>(null)
  const [showActionsId, setShowActionsId] = useState<string | null>(null)

  // Live voice mode
  const [live, setLive] = useState(initialLive)
  useEffect(() => {
    if (initialLive) setLive(true)
  }, [initialLive])
  const [liveState, setLiveState] = useState<LightState | undefined>(undefined)
  const [liveNote, setLiveNote] = useState<string | undefined>(undefined)
  // The server has no Live front, or this phone has Talk off: Live is the pill of turns.
  const [talkOff, setTalkOff] = useState(false)
  const wordBeatRef = useRef<(() => void) | null>(null)
  const speakingRef = useRef<Speaking | null>(null)
  // The last spoken turn's stages (report 43, step 1), sent when it ends or is cut off.
  const timingRef = useRef<VoiceClock | null>(null)
  // The live voice socket for Live's turns, when this phone has it on; it opens with the first
  // utterance and closes with the chat.
  const liveVoice = useRef<LiveVoice | null>(null)
  useEffect(() => {
    let current = true
    void session.live?.().then(
      (socket) => {
        if (current) liveVoice.current = socket
        else socket?.close()
      },
      () => {},
    )
    return () => {
      current = false
      liveVoice.current?.close()
      liveVoice.current = null
    }
  }, [session])
  // One voice at a time: a reply read aloud, or Live's reply as it is written. Without this a
  // tap on Read aloud while Live was speaking, or a second tap, added another voice saying the
  // same text (the founder, 2026-11-03).
  const [readingId, setReadingId] = useState<string | null>(null)
  // Tells the server how much of the reply being said was heard, when it is stopped before
  // its end: talked over, tapped, or Live closed (V15).
  const cutRef = useRef<(() => void) | null>(null)
  const quiet = useCallback(() => {
    cutRef.current?.()
    cutRef.current = null
    speakingRef.current?.stop()
    speakingRef.current = null
    if (timingRef.current) session.timings?.(timingRef.current)
    timingRef.current = null
    setReadingId(null)
  }, [session])
  useEffect(() => quiet, [quiet])
  useEffect(() => {
    if (!live) quiet()
  }, [live, quiet])
  useEffect(
    () => () => {
      if (choiceTimer.current) clearTimeout(choiceTimer.current)
    },
    [],
  )

  // Dictation
  const [dictating, setDictating] = useState(false)
  const dictationRec = useRef<Recording | null>(null)
  const dictations = useRef(0) // which dictation is the current one (`toggleDictation`)

  // Attachments modal
  const [attachModal, setAttachModal] = useState(false)
  const [fileToKeep, setFileToKeep] = useState<DeviceFile | null>(null)
  const [fileMine, setFileMine] = useState(false)
  const [linkToKeep, setLinkToKeep] = useState('')
  const [keeping, setKeeping] = useState(false)
  const [keepError, setKeepError] = useState('')

  const scroll = useRef<ScrollView>(null)
  const atFoot = useRef(true)
  const unsent = useRef<{ said: string; id: string } | null>(null)
  // Which send is the current one: a turn spoken over a reply still being written takes over,
  // and the send it replaced ends with no error, no words put back and nothing shown.
  const sends = useRef(0)
  const loadFailed = useRef(false)

  // The line about today, asked for beside the chat and never waited on: it costs three more
  // requests (the calendar among them), and a turn's reply waited behind it, shown twice and
  // with Send off, at the end of every message.
  const loadToday = useCallback(async () => {
    if (session.today) {
      try {
        const today = await session.today()
        const count = today.items.length
        setTodayOpenCount(count)
        if (count > 0) {
          // All-day events come first, starting at midnight: the first with an hour is meant.
          const firstEvent = today.events.find((event) => !event.all_day)
          const firstTime = firstEvent?.start ? firstEvent.start.slice(11, 16) : null
          setTodaySummary(
            `${count} ${count === 1 ? 'thing' : 'things'} today${firstTime ? `, the first at ${firstTime}` : ''}`,
          )
        } else {
          setTodaySummary('Nothing open today. Tell Sakha what is on your mind.')
        }
      } catch {}
    }
  }, [session])

  /** A Talk turn ended on an action that waits for the person's yes (ADR 0010): the
   * approval cards sit at the top of the conversation, so the chat goes there, and the
   * reply that comes with it does not pull the view back to the foot. */
  const toCards = useCallback(() => {
    reading.current = true
    scroll.current?.scrollTo({ y: 0, animated: true })
  }, [])

  /** `drawn` runs in the same render as the stored messages: the reply being written goes
   * as its stored copy comes, never both at once. */
  const load = useCallback(
    async (drawn?: () => void) => {
      void loadToday()
      try {
        const [log, pending, questions, listed] = await Promise.all([
          session.conversation(),
          session.approvals(),
          session.questions(),
          session.tasks(),
        ])
        // A look that finds nothing new changes nothing, so the screen is not drawn again.
        setMessages((held) => same(held, withEarlier(held, log)))
        setMore((known) => known ?? log.length >= CHAT_PAGE)
        setCards((held) => same(held, pending))
        setAsked((held) => same(held, questions))
        setTasks((held) => same(held, listed))
        setLoaded(true)
        // A look that failed said so; the next that works takes its word back (and only its
        // own: a send's error stays until the next send).
        if (loadFailed.current) {
          loadFailed.current = false
          setError('')
        }
        drawn?.()
      } catch (e) {
        loadFailed.current = true
        setError(message(e))
      }
    },
    [session, loadToday],
  )

  const earlier = async () => {
    const first = messages[0]
    if (!first) return
    setError('')
    try {
      const older = await session.conversation(first.id)
      reading.current = true
      setMessages((held) => [...older.filter((m) => !held.some((h) => h.id === m.id)), ...held])
      setMore(older.length >= CHAT_PAGE)
    } catch (e) {
      setError(message(e))
    }
  }

  const inFront = useInFront()
  useEffect(() => {
    if (inFront) void load()
  }, [inFront, load])

  useEffect(() => {
    let current = true
    void session.debugSharing().then(
      (sharing) => {
        if (current) setReported(sharing.reports.map((report) => report.message_id))
      },
      () => {},
    )
    return () => {
      current = false
    }
  }, [session])

  const waiting = !busy && awaitsReply(messages)
  const work = workLine(tasks)
  const lastMessage = messages.at(-1)
  const readBack = lastMessage?.citations ?? []
  const shownCitations = readBack.length ? readBack : citations
  const notice = disclosure || messages.find((m) => m.disclosure)?.disclosure || ''
  const [gaveUp, setGaveUp] = useState(false)
  const owedSince = Date.parse(messages.at(-1)?.at ?? '')

  useEffect(() => {
    setGaveUp(false)
    if (waiting && inFront)
      return keepLooking(
        load,
        () => setGaveUp(true),
        Number.isNaN(owedSince) ? undefined : owedSince,
      )
  }, [waiting, inFront, load, owedSince])

  const shown = async (turn: Schemas['TurnOut'] | null, drawn?: () => void) => {
    if (turn?.disclosure) setDisclosure(turn.disclosure)
    setCitations(turn?.citations ?? [])
    await load(drawn)
  }

  const answer = async (
    card: Schemas['QuestionCard'],
    chosen: string[],
    other: string | null,
    skip = false,
  ) => {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const out = await session.answer(card.id, chosen, other, skip)
      await shown(out)
      // Through the Live pill the reply is said here; a Talk session is told by the server.
      if (live && talkOff && out?.reply && !out.held) sayAside(out.reply, !out.provider_data)
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  /** With `source` the reply comes from the live socket's turn instead of the stream route;
   * `sameId` is the message id an utterance already had on the socket, so that a turn the
   * server started there is answered once when the words come again over HTTP. */
  const send = async (
    explicitText?: string,
    timing?: VoiceClock,
    source?: Source,
    sameId?: string,
  ) => {
    const said = (explicitText ?? text).trim()
    // Typing waits for the reply; a spoken turn (timed) is said over it and takes its place.
    if (!said || (busy && !timing)) return
    const mine = ++sends.current
    const current = () => mine === sends.current
    setBusy(true)
    setError('')
    setSent(said)
    if (!explicitText) setText('')
    const id =
      source?.id ?? sameId ?? (unsent.current?.said === said ? unsent.current.id : clientId())

    // If live voice is active, speak reply sentence-by-sentence as it arrives
    let voiceQueue: ReturnType<typeof openVoice> | null = null
    let readHandler: ReturnType<typeof readAlong> | null = null
    let reached = -1 // where in the reply, as read aloud, the voice's latest word starts
    let cut: (() => void) | null = null
    quiet()
    if (timing) timingRef.current = timing
    const timed = () => {
      if (timing) session.timings?.(timing)
    }
    // A reply that read the calendar is said by this phone's voice, never by one that trains
    // (report 47); the server shows such a reply only whole, so no sentence was asked before.
    let theirs = false
    if (live) {
      setLiveState('thinking')
      const cloud = session.cloudSpeech
        ? (t: string, sig: AbortSignal, waiting?: boolean) =>
            (theirs ? undefined : session.cloudSpeech?.(t, sig, waiting)) ??
            Promise.resolve({ audio: null, off: true })
        : undefined
      voiceQueue = openVoice(
        (at) => {
          reached = Math.max(reached, at)
          timing?.mark('sounded_ms')
          wordBeatRef.current?.()
        },
        () => {
          timing?.mark('total_ms')
          timed()
          if (cutRef.current === cut) cutRef.current = null
          if (speakingRef.current === voiceQueue) speakingRef.current = null
          setLiveState(undefined)
        },
        // No voice for the sentence, in the cloud or on this phone: it is on the screen, and
        // the person is told so instead of hearing nothing (report 48 D7).
        () => setLiveNote(UNVOICED),
        cloud,
      )
      speakingRef.current = voiceQueue
      readHandler = voiceQueue
        ? readAlong(
            (sentence) => {
              // A reply the person talked over says nothing more.
              if (speakingRef.current !== voiceQueue) return
              setLiveState('speaking')
              voiceQueue?.add(sentence)
            },
            () => voiceQueue?.hush(),
          )
        : null
    }

    try {
      const show = (chunk: string) => {
        if (!current()) return
        if (chunk.trim()) timing?.mark('written_ms')
        setWriting(chunk)
        if (live && readHandler) {
          readHandler.show(plainText(readReply(chunk, false)))
        }
      }
      const replying = source ? source.reply(show) : session.say(said, show, id, live)
      if (voiceQueue && session.heard) {
        cut = () => {
          const at = reached
          void replying
            .then((t) => {
              const heard = t?.reply ? heardUpTo(plainText(readReply(t.reply)), at) : null
              if (heard) return session.heard?.(id, heard)
            })
            .catch(() => {})
        }
        cutRef.current = cut
      }
      const turn = await replying
      if (!current()) return // its reply is stored, and shown when the chat loads
      unsent.current = null
      if (live && turn?.reply && readHandler) {
        theirs = Boolean(turn.provider_data)
        readHandler.end(plainText(readReply(turn.reply)))
      }
      // No more sentences: once the last is said, Live listens again. Without this the pill
      // stayed on Speaking after the first reply and never listened again.
      voiceQueue?.close()
      if (!voiceQueue) {
        timing?.mark('total_ms')
        timed()
      }
      await shown(turn, () => {
        if (!current()) return
        setSent('')
        setWriting('')
        setBusy(false)
      })
    } catch (e) {
      if (!current()) return // replaced by the turn said over it, which is not an error
      timed()
      setError(message(e))
      unsent.current = { said, id }
      if (!explicitText) setText(said)
      if (live) setLiveState(undefined)
    } finally {
      if (current()) {
        setSent('')
        setWriting('')
        setBusy(false)
      }
    }
  }

  /** Words said in Live that answer the open question card ("the first one", "pahilo", an
   * option's own words): the option lights as a tap would and the answer goes after
   * `CHOICE_SHOWN_MS`, so the person sees what was heard; a tap on the card in that time
   * changes it. With no card or no match, nothing is done and the words take a chat turn. */
  const chose = (words: string, timing: VoiceClock, choice?: string | null): boolean => {
    const card = askedRef.current[0]
    // The server's reading of the words first (step 2.3), the device's when it gave none.
    const option = card ? (choice ?? parseSpokenChoice(words, card.options)) : null
    if (!card || !option) return false
    session.timings?.(timing)
    setSpoken((now) => ({ card: card.id, option, n: (now?.n ?? 0) + 1 }))
    setLiveState(undefined)
    if (card.multi) return true
    if (choiceTimer.current) clearTimeout(choiceTimer.current)
    choiceTimer.current = setTimeout(() => {
      choiceTimer.current = null
      void answer(card, [option], null)
    }, CHOICE_SHOWN_MS)
    return true
  }

  // Live voice input turn from LivePill
  // Over the live socket (`said`) the words come back without an upload and take their turn
  // there at once; a socket that cannot be had again sends the kept frames as the clip.
  const handleLiveTurn = async (
    clipFile: DeviceFile | null,
    earlyPromise?: Promise<string | null>,
    said?: Streamed,
  ) => {
    if (!session.words && !session.voice) return
    const timing = voiceClock('android')
    setLiveState('thinking')
    setLiveNote(undefined)
    try {
      let clip = clipFile
      let more: DeviceFile[] = []
      const socket = liveVoice.current
      if (said && socket) {
        timing.over('socket')
        // With no question card open the words take their turn on the server at once; with
        // one, they may be a choice, so only the words come back.
        const turn = !askedRef.current[0]
        let heard: LiveWords | undefined
        try {
          heard = await said.end(turn)
        } catch (e) {
          if (!(e instanceof LiveError && e.status === 0)) throw e
          timing.over('clip')
          ;[clip = null, ...more] = said.clips()
        }
        if (heard !== undefined) {
          const words = heard?.text.trim() ?? ''
          if (!heard || !words) {
            setLiveState(undefined)
            return
          }
          timing.mark('heard_ms')
          if (chose(words, timing)) return
          await send(words, timing, replyOver(socket, said.id, heard.text, turn))
          return
        }
      }
      let transcript = ''
      let choice: string | null | undefined
      if (earlyPromise) {
        transcript = ((await earlyPromise) ?? '').trim()
      }
      if (!transcript && clip) {
        if (session.words) {
          const res = await session.words(clip, askedRef.current[0]?.id)
          // A dump longer than one clip: the rest of it, in order.
          const after = await wordsOf(more, session.words)
          transcript = [res.transcript.trim(), after].filter(Boolean).join(' ')
          if (!after) choice = res.choice
        } else if (session.voice) {
          const res = await session.voice(clip)
          transcript = res.transcript.trim()
        }
      }
      if (transcript) {
        timing.mark('heard_ms')
        if (chose(transcript, timing, choice)) return
        await send(transcript, timing, undefined, said?.id)
      } else {
        setLiveState(undefined)
      }
    } catch (e) {
      setError(message(e))
      setLiveState(undefined)
    }
  }

  // Dictation into text field
  const toggleDictation = async () => {
    if (dictating) {
      // A second tap while the microphone still opens ends that opening too (`dictations`).
      if (!dictationRec.current) dictations.current += 1
      dictationRec.current?.finish()
      dictationRec.current = null
      setDictating(false)
      return
    }
    if (!session.words) return
    const mine = ++dictations.current
    setDictating(true)
    try {
      const rec = await record(
        () => {},
        async (clip: Clip) => {
          if (mine !== dictations.current) return // ended, or the chat was left
          setDictating(false)
          dictationRec.current = null
          if (clip.heardSpeech && clip.file && session.words) {
            try {
              const res = await session.words(clip.file)
              const spoken = res.transcript.trim()
              if (spoken) {
                setText((prev) => (prev.trim() ? `${prev.trim()} ${spoken}` : spoken))
              }
            } catch (e) {
              setError(message(e))
            }
          }
        },
      )
      if (mine !== dictations.current) {
        rec.cancel()
        return
      }
      dictationRec.current = rec
    } catch {
      if (mine === dictations.current) setDictating(false)
    }
  }

  // Leaving the chat ends a dictation: the microphone is not kept open for a box nobody sees.
  useEffect(
    () => () => {
      dictations.current += 1
      dictationRec.current?.cancel()
      dictationRec.current = null
    },
    [],
  )

  const [deciding, setDeciding] = useState(false)
  const [settled, setSettled] = useState('')
  const decide = async (card: Schemas['ActionCard'], approve: boolean) => {
    if (deciding) return
    setDeciding(true)
    setError('')
    setSettled('')
    try {
      setSettled(decisionText(await session.decide(card.id, approve), approve))
      await load()
    } catch (e) {
      setError(message(e))
    } finally {
      setDeciding(false)
    }
  }

  const openReport = (id: string) => {
    setReporting(id)
    setReason('')
    setNote('')
    setReportError('')
    setReportStatus('')
  }

  const submitReport = async () => {
    if (!reporting || !reason || reportBusy) return
    setReportBusy(true)
    setReportError('')
    try {
      const id = await session.reportReply(reporting, {
        reason,
        ...(note.trim() ? { note: note.trim() } : {}),
      })
      setReported((held) => [...new Set([...held, reporting])])
      setReporting(null)
      setReportStatus(id ? 'Reported.' : 'This reply was already reported.')
    } catch (e) {
      setReportError(
        e instanceof Error && e.message === 'Reply not found.'
          ? e.message
          : 'Could not send report. Try again.',
      )
    } finally {
      setReportBusy(false)
    }
  }

  const withdrawReport = async (id: string) => {
    setReportError('')
    try {
      await session.withdrawReplyReport(id)
      setReported((held) => held.filter((item) => item !== id))
      setReportStatus('Report withdrawn.')
    } catch (e) {
      setReportError(message(e))
    }
  }

  const copyReply = (replyText: string) => {
    Clipboard.setString(replyText)
    setReportStatus('Copied to clipboard.')
  }

  // One object for the life of the chat: a new one at each render restarted Talk, which opened
  // a new Live session every turn and lost the conversation (the founder's test, 2026-11-04).
  const talkSession = useMemo<TalkSession | null>(
    () =>
      session.talk && session.talkAudio
        ? {
            talk: session.talk.bind(session),
            talkAudio: session.talkAudio.bind(session),
            ...(session.bargeIn ? { bargeIn: session.bargeIn.bind(session) } : {}),
          }
        : null,
    [session],
  )

  /** Words Talk asks the phone to say itself (a turn the front left silent, a crisis answer,
   * or a reply with a provider's data, which only a voice on the device may say). */
  const speakTalk = useCallback(
    (text: string, cloud: boolean, onEnd: () => void): Speaking | null => {
      const asked =
        cloud && session.cloudSpeech
          ? (t: string, sig: AbortSignal, waiting?: boolean) =>
              session.cloudSpeech?.(t, sig, waiting) ?? Promise.resolve({ audio: null, off: true })
          : undefined
      return speak(text, () => {}, onEnd, asked)
    },
    [session],
  )

  /** Says a reply made outside a spoken turn (a card's answer) while the Live pill runs: it
   * does not listen meanwhile, so Sakha's own voice is never heard as the person's. */
  const sayAside = (text: string, cloud: boolean) => {
    quiet()
    setLiveState('speaking')
    const asked =
      cloud && session.cloudSpeech
        ? (t: string, sig: AbortSignal, waiting?: boolean) =>
            session.cloudSpeech?.(t, sig, waiting) ?? Promise.resolve({ audio: null, off: true })
        : undefined
    const voice: Speaking | null = speak(
      text,
      () => {},
      () => {
        if (speakingRef.current !== voice) return
        speakingRef.current = null
        setLiveState(undefined)
      },
      asked,
    )
    speakingRef.current = voice
    if (!voice) setLiveState(undefined)
  }

  /** Reads one reply aloud, after stopping any voice already speaking; a second tap on the
   * reply being read stops it. */
  const readAloud = (id: string, replyText: string) => {
    const again = readingId === id
    quiet()
    if (again) return
    // A reply that read the calendar is said by the phone's own voice: the cloud voice trains
    // on what it is sent (report 47).
    const theirs = messages.find((m) => m.id === id)?.provider_data ?? true
    const cloud =
      session.cloudSpeech && !theirs
        ? (t: string, sig: AbortSignal, waiting?: boolean) =>
            session.cloudSpeech?.(t, sig, waiting) ?? Promise.resolve({ audio: null, off: true })
        : undefined
    const voice: Speaking | null = speak(
      replyText,
      () => {},
      () => {
        if (speakingRef.current !== voice) return
        speakingRef.current = null
        setReadingId(null)
      },
      cloud,
    )
    speakingRef.current = voice
    setReadingId(voice ? id : null)
  }

  // Pick file for attachment
  const pickAttachment = async () => {
    if (!session.pick) return
    setAttachModal(false)
    setKeepError('')
    try {
      const picked = await session.pick()
      if (picked) {
        setFileToKeep(picked)
        setFileMine(false)
      }
    } catch (e) {
      setError(message(e))
    }
  }

  // A refusal is said in the sheet that is open, where the person is looking, and Keep is
  // off while a file or page is being kept, so a second tap does not keep it twice.
  const saveFileAttachment = async () => {
    if (!fileToKeep || !session.keep || keeping) return
    setKeeping(true)
    setKeepError('')
    try {
      await session.keep(fileToKeep, fileMine)
      setFileToKeep(null)
      setReportStatus(`Kept ${fileToKeep.name}.`)
    } catch (e) {
      setKeepError(message(e))
    } finally {
      setKeeping(false)
    }
  }

  const saveLinkAttachment = async () => {
    const url = linkToKeep.trim()
    if (!url || !session.keepLink || keeping) return
    setKeeping(true)
    setKeepError('')
    try {
      await session.keepLink(url)
      setLinkToKeep('')
      setAttachModal(false)
      setReportStatus('Page kept.')
    } catch (e) {
      setKeepError(message(e))
    } finally {
      setKeeping(false)
    }
  }

  const keepRefused = keepError ? (
    <Text accessibilityLiveRegion="polite" style={{ color: color.danger, fontSize: font.size.md }}>
      {keepError}
    </Text>
  ) : null

  const last = messages.at(-1)
  // Worked out once a render, not in every row: the latest reply (its actions show) and the
  // day lines between messages.
  const lastReplyId = messages.findLast((m) => m.role === 'assistant')?.id
  const dividers = useMemo(() => {
    const lines = new Map<string, string>()
    let before = ''
    for (const m of messages) {
      const day = dayDivider(m.at)
      if (day && day !== before) lines.set(m.id, day)
      before = day
    }
    return lines
  }, [messages])
  const rowActions = useRef<RowActions>(null as unknown as RowActions)
  rowActions.current = {
    toggle: (id, actions) => {
      setShowTimeId((cur) => (cur === id ? null : id))
      if (actions) setShowActionsId((cur) => (cur === id ? null : id))
    },
    copy: copyReply,
    sources: setSources,
    read: readAloud,
    report: openReport,
    withdraw: (id) => void withdrawReport(id),
    link: setOpening,
  }

  return (
    <View style={{ flex: 1 }}>
      <LinkSheet href={opening} onClose={() => setOpening(null)} />
      {/* 3.1 Top Bar: Drawer toggle, "Sakha", Today calendar icon */}
      <View
        style={{
          flexDirection: 'row',
          alignItems: 'center',
          justifyContent: 'space-between',
          paddingHorizontal: space.lg,
          paddingTop: space.md,
          paddingBottom: space.sm,
        }}
      >
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Open menu"
          onPress={onOpenMenu}
          style={{ minWidth: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center' }}
        >
          <Icon name="menu" size={24} color={color.text} />
        </Pressable>

        <Text style={{ color: color.text, fontSize: font.size.lg, fontWeight: '600' }}>Sakha</Text>

        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Today's plan"
          onPress={onOpenToday}
          style={{
            minWidth: 44,
            minHeight: 44,
            alignItems: 'center',
            justifyContent: 'center',
            position: 'relative',
          }}
        >
          <Icon name="calendar" size={24} color={color.text} />
          {todayOpenCount > 0 ? (
            <View
              style={{
                position: 'absolute',
                top: -4,
                right: -4,
                minWidth: 16,
                height: 16,
                borderRadius: 8,
                backgroundColor: color.accentFill,
                alignItems: 'center',
                justifyContent: 'center',
                paddingHorizontal: 3,
              }}
            >
              <Text style={{ color: color.accentText, fontSize: 10, fontWeight: '700' }}>
                {todayOpenCount}
              </Text>
            </View>
          ) : null}
        </Pressable>
      </View>

      <ScrollView
        ref={scroll}
        accessibilityLabel="Conversation"
        // With the keyboard up, the first tap on Approve or an option acts, not only hides it.
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ padding: space.lg, gap: space.md }}
        // Follows the foot only for someone already there: a reply written or a row opened
        // no longer pulls a person reading higher up to the bottom.
        scrollEventThrottle={100}
        onScroll={({ nativeEvent: { contentOffset, contentSize, layoutMeasurement } }) => {
          atFoot.current =
            contentSize.height - contentOffset.y - layoutMeasurement.height < AT_FOOT_PX
        }}
        onContentSizeChange={() => {
          if (!reading.current && atFoot.current) scroll.current?.scrollToEnd({ animated: false })
          reading.current = false
        }}
      >
        {/* Approvals */}
        {cards.map((card) => (
          <ApprovalCard
            key={card.id}
            card={card}
            busy={deciding}
            onApprove={() => void decide(card, true)}
            onReject={() => void decide(card, false)}
          />
        ))}

        {settled ? (
          <Text
            accessibilityLiveRegion="polite"
            style={{ color: color.textMuted, fontSize: font.size.md }}
          >
            {settled}
          </Text>
        ) : null}

        {more ? (
          <Button label="Earlier messages" variant="secondary" onPress={() => void earlier()} />
        ) : null}

        {/* 3.1 Empty day greeting + one-line plan card */}
        {loaded && messages.length === 0 ? (
          <View style={{ gap: space.md, paddingVertical: space.xl, alignItems: 'center' }}>
            <Text
              style={{
                color: color.text,
                fontSize: font.size.display,
                fontWeight: '700',
                textAlign: 'center',
              }}
            >
              Namaste
            </Text>
            <Text style={{ color: color.textMuted, fontSize: font.size.md, textAlign: 'center' }}>
              {greetingText()}
            </Text>

            {todaySummary ? (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`Today's plan: ${todaySummary}`}
                onPress={onOpenToday}
                style={{
                  width: '100%',
                  backgroundColor: color.surface,
                  borderWidth: 1,
                  borderColor: color.border,
                  borderRadius: radius.md,
                  padding: space.md,
                  marginTop: space.sm,
                }}
              >
                <Text style={{ color: color.accent, fontWeight: '600', fontSize: font.size.sm }}>
                  TODAY
                </Text>
                <Text style={{ color: color.text, fontSize: font.size.md, marginTop: space.xs }}>
                  {todaySummary}
                </Text>
              </Pressable>
            ) : null}

            <Text style={{ color: color.textMuted, fontSize: font.size.sm, marginTop: space.sm }}>
              Ask about your day, or tell Sakha what you need.
            </Text>
          </View>
        ) : null}

        {/* Conversation with Day Dividers */}
        {messages.map((m) => (
          <MessageRow
            key={m.id}
            message={m}
            divider={dividers.get(m.id) ?? ''}
            showTime={showTimeId === m.id}
            showActions={m.id === lastReplyId || showActionsId === m.id}
            citations={m === last ? shownCitations : (m.citations ?? NONE)}
            reading={readingId === m.id}
            reported={reported.includes(m.id)}
            actions={rowActions}
          />
        ))}

        {/* Temporary bubble while message is sending */}
        {sent && !(last?.role === 'user' && last.text === sent) ? (
          <View
            accessibilityLabel={`You: ${sent}`}
            style={{
              alignSelf: 'flex-end',
              maxWidth: '82%',
              backgroundColor: color.surfaceMuted,
              borderRadius: radius.lg,
              paddingHorizontal: space.lg,
              paddingVertical: space.md,
            }}
          >
            <Text
              style={{
                color: color.text,
                fontSize: font.size.md,
                lineHeight: font.size.md * font.lineHeight,
              }}
            >
              {sent}
            </Text>
          </View>
        ) : null}

        {/* Writing placeholder */}
        {writing ? (
          <View
            accessibilityLabel={`Sakha: ${plainText(readReply(writing, false))}`}
            style={{ width: '100%', paddingVertical: space.xs }}
          >
            <ReplyText text={writing} final={false} onLink={setOpening} />
          </View>
        ) : null}

        {work ? (
          <Text
            accessibilityLiveRegion="polite"
            style={{ color: color.textMuted, fontSize: font.size.sm }}
          >
            {work}
          </Text>
        ) : null}
        {waiting && last?.role === 'user' ? (
          <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
            {waitingLine(taskFor(tasks, last.id), gaveUp)}
          </Text>
        ) : null}

        {/* Question Cards */}
        {asked.map((card) => (
          <QuestionCard
            key={card.id}
            card={card}
            busy={busy}
            spoken={spoken?.card === card.id ? spoken : null}
            onAnswer={(chosen, other) => void answer(card, chosen, other)}
            onSkip={() => void answer(card, [], null, true)}
          />
        ))}

        {error ? (
          <Text
            accessibilityLiveRegion="polite"
            style={{ color: color.danger, fontSize: font.size.md }}
          >
            {error}
          </Text>
        ) : null}

        {reportStatus ? (
          <Text accessibilityLiveRegion="polite" style={{ color: color.text }}>
            {reportStatus}
          </Text>
        ) : null}

        {!reporting && reportError ? (
          <Text accessibilityRole="alert" style={{ color: color.danger }}>
            {reportError}
          </Text>
        ) : null}
      </ScrollView>

      {sources ? (
        <Sources citations={sources} session={session} onClose={() => setSources(null)} />
      ) : null}

      {/* Report Modal */}
      <Modal
        visible={reporting !== null}
        transparent
        animationType="slide"
        onRequestClose={() => {
          if (!reportBusy) setReporting(null)
        }}
      >
        <View style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: '#0008' }}>
          <ScrollView
            accessibilityViewIsModal
            keyboardShouldPersistTaps="handled"
            style={{ maxHeight: '90%' }}
            contentContainerStyle={{
              backgroundColor: color.surface,
              borderTopLeftRadius: radius.lg,
              borderTopRightRadius: radius.lg,
              padding: space.lg,
              paddingBottom: insets.bottom + space.lg, // clear of the navigation bar
              gap: space.sm,
            }}
          >
            <Text
              accessibilityRole="header"
              style={{ color: color.text, fontSize: font.size.lg, fontWeight: '700' }}
            >
              Report this reply
            </Text>
            <Text style={{ color: color.text, fontSize: font.size.md }}>
              Why are you reporting it?
            </Text>
            {reportReasons.map((item) => (
              <Pressable
                key={item.value}
                accessibilityRole="radio"
                accessibilityLabel={item.label}
                accessibilityState={{ checked: reason === item.value }}
                onPress={() => setReason(item.value)}
                style={{
                  minHeight: 44,
                  justifyContent: 'center',
                  paddingHorizontal: space.sm,
                  borderWidth: 1,
                  borderColor: reason === item.value ? color.accent : color.border,
                  borderRadius: radius.md,
                }}
              >
                <Text style={{ color: color.text, fontSize: font.size.md }}>
                  {reason === item.value ? 'Selected: ' : ''}
                  {item.label}
                </Text>
              </Pressable>
            ))}
            <TextInput
              accessibilityLabel="Note (optional)"
              placeholder="Note (optional)"
              placeholderTextColor={color.textMuted}
              value={note}
              maxLength={500}
              multiline
              onChangeText={setNote}
              style={{
                minHeight: 80,
                borderWidth: 1,
                borderColor: color.border,
                borderRadius: radius.md,
                color: color.text,
                padding: space.sm,
                fontSize: font.size.md,
              }}
            />
            <Text style={{ color: color.textMuted }}>{note.length}/500 characters</Text>
            <Text style={{ color: color.text, fontSize: font.size.md }}>{reportConsent}</Text>
            {reportError ? (
              <Text accessibilityRole="alert" style={{ color: color.danger }}>
                {reportError}
              </Text>
            ) : null}
            <View style={{ flexDirection: 'row', gap: space.sm }}>
              <Button
                label="Cancel"
                variant="secondary"
                disabled={reportBusy}
                onPress={() => setReporting(null)}
              />
              <Button
                label="Send report"
                disabled={!reason || reportBusy}
                onPress={() => void submitReport()}
              />
            </View>
          </ScrollView>
        </View>
      </Modal>

      {/* Attachment Sheet / Modal */}
      <Modal
        visible={attachModal}
        transparent
        animationType="fade"
        onRequestClose={() => setAttachModal(false)}
      >
        <View style={{ flex: 1, justifyContent: 'flex-end', backgroundColor: '#0008' }}>
          <View
            style={{
              backgroundColor: color.surface,
              borderTopLeftRadius: radius.lg,
              borderTopRightRadius: radius.lg,
              padding: space.lg,
              paddingBottom: insets.bottom + space.lg,
              gap: space.md,
            }}
          >
            <Text style={{ color: color.text, fontSize: font.size.lg, fontWeight: '700' }}>
              Add to Sakha
            </Text>
            <Button
              variant="secondary"
              label="File or photo"
              onPress={() => void pickAttachment()}
            />
            <TextInput
              accessibilityLabel="A link to keep"
              placeholder="Or paste link"
              placeholderTextColor={color.textMuted}
              value={linkToKeep}
              onChangeText={setLinkToKeep}
              style={{
                borderWidth: 1,
                borderColor: color.border,
                borderRadius: radius.md,
                color: color.text,
                padding: space.md,
                fontSize: font.size.md,
              }}
            />
            <Button
              variant="secondary"
              label="Keep link"
              disabled={!linkToKeep.trim() || keeping}
              onPress={() => void saveLinkAttachment()}
            />
            {keepRefused}
            <Button variant="quiet" label="Cancel" onPress={() => setAttachModal(false)} />
          </View>
        </View>
      </Modal>

      {/* Confirmation when file chosen */}
      {fileToKeep ? (
        <Modal visible transparent animationType="slide" onRequestClose={() => setFileToKeep(null)}>
          <View
            style={{
              flex: 1,
              justifyContent: 'center',
              backgroundColor: '#0008',
              padding: space.lg,
            }}
          >
            <View
              style={{
                backgroundColor: color.surface,
                borderRadius: radius.lg,
                padding: space.lg,
                gap: space.md,
              }}
            >
              <Text style={{ color: color.text, fontSize: font.size.lg, fontWeight: '700' }}>
                Keep this file?
              </Text>
              <Text style={{ color: color.text, fontSize: font.size.md }}>{fileToKeep.name}</Text>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.md }}>
                <Switch
                  accessibilityLabel="I wrote this"
                  value={fileMine}
                  onValueChange={setFileMine}
                />
                <Text style={{ color: color.text, fontSize: font.size.md, flex: 1 }}>
                  I wrote this. Sakha sorts your own words; anyone else&apos;s it only reads when
                  you ask.
                </Text>
              </View>
              {keepRefused}
              <View style={{ flexDirection: 'row', gap: space.sm }}>
                <Button variant="secondary" label="Cancel" onPress={() => setFileToKeep(null)} />
                <Button label="Keep" disabled={keeping} onPress={() => void saveFileAttachment()} />
              </View>
            </View>
          </View>
        </Modal>
      ) : null}

      {/* 3.3 The Composer or 3.4 Live Floating Pill */}
      {live && !talkOff && talkSession ? (
        /* Talk through the Live front (A-99): hands-free, nothing to send */
        <View style={{ paddingHorizontal: space.md, paddingBottom: space.md }}>
          <TalkPill
            session={talkSession}
            speakText={speakTalk}
            onChanged={(needsYes) => void load(needsYes ? toCards : undefined)}
            onUnavailable={() => setTalkOff(true)}
            onEnd={() => setLive(false)}
            waitForTap={initialLive && liveWaitsForTap}
          />
        </View>
      ) : live ? (
        /* 3.4 Live mode pill overlay over chat bottom */
        <View style={{ paddingHorizontal: space.md, paddingBottom: space.md }}>
          <LivePill
            waitForTap={initialLive && liveWaitsForTap}
            onVoiceTurn={handleLiveTurn}
            live={() => liveVoice.current}
            onEnd={() => setLive(false)}
            onInterrupt={() => {
              quiet()
              setLiveState(undefined)
            }}
            bargeIn={
              session.bargeIn ? () => session.bargeIn?.() ?? Promise.resolve(false) : undefined
            }
            externalState={liveState}
            note={liveNote}
            onWordBeatRef={(beatFn) => {
              wordBeatRef.current = beatFn
            }}
            onEarlyWords={
              session.words
                ? (file) => session.words?.(file).then((r) => r.transcript) ?? Promise.resolve(null)
                : undefined
            }
          />
        </View>
      ) : (
        /* 3.3 Composer: rounded box, "+", text, dictation, Live / Send */
        <View
          style={{
            paddingHorizontal: space.md,
            paddingVertical: space.sm,
            borderTopColor: color.border,
            borderTopWidth: 1,
          }}
        >
          <View
            style={{
              flexDirection: 'row',
              alignItems: 'center',
              backgroundColor: color.surface,
              borderColor: color.border,
              borderWidth: 1,
              borderRadius: radius.pill,
              paddingHorizontal: space.sm,
              gap: space.xs,
              minHeight: 48,
            }}
          >
            {/* Attachment Button "+" */}
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Add attachment"
              onPress={() => {
                setKeepError('')
                setAttachModal(true)
              }}
              style={{
                width: 44,
                height: 44,
                borderRadius: radius.pill,
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <Icon name="plus" size={20} color={color.textMuted} />
            </Pressable>

            {/* Multiline Text Input */}
            <TextInput
              accessibilityLabel="Message"
              placeholder="Ask Sakha"
              placeholderTextColor={color.textMuted}
              multiline
              value={text}
              onChangeText={setText}
              style={{
                flex: 1,
                minHeight: 40,
                maxHeight: 120,
                color: color.text,
                fontSize: font.size.md,
                paddingHorizontal: space.xs,
                paddingVertical: space.xs,
              }}
            />

            {/* Dictation Button */}
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Dictate"
              onPress={() => void toggleDictation()}
              style={{
                width: 44,
                height: 44,
                borderRadius: radius.pill,
                alignItems: 'center',
                justifyContent: 'center',
                backgroundColor: dictating ? color.accentFill : 'transparent',
              }}
            >
              <Icon
                name="microphone"
                size={20}
                color={dictating ? color.accentText : color.textMuted}
              />
            </Pressable>

            {/* Live mode / Send button */}
            {text.trim().length > 0 ? (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Send"
                disabled={busy}
                onPress={() => void send()}
                style={{ width: 44, height: 44, alignItems: 'center', justifyContent: 'center' }}
              >
                {/* A 36 circle to see, in a 44 box to hit. */}
                <View
                  style={{ width: 36, height: 36, alignItems: 'center', justifyContent: 'center' }}
                >
                  <AccentFill radius={18} />
                  <Icon name="arrow-up" size={18} color={color.accentText} />
                </View>
              </Pressable>
            ) : (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Live"
                onPress={() => setLive(true)}
                style={{ width: 44, height: 44, alignItems: 'center', justifyContent: 'center' }}
              >
                <View
                  style={{ width: 36, height: 36, alignItems: 'center', justifyContent: 'center' }}
                >
                  <AccentFill radius={18} />
                  <Breathing size={36} />
                  <Icon name="audio-lines" size={18} color={color.accentText} />
                </View>
              </Pressable>
            )}
          </View>

          {/* AI assistant disclaimer */}
          <Text
            style={{
              color: color.textMuted,
              fontSize: font.size.sm - 2,
              textAlign: 'center',
              marginTop: space.xs,
            }}
          >
            {notice || 'Sakha is an AI, not a person.'}
          </Text>
        </View>
      )}
    </View>
  )
}
