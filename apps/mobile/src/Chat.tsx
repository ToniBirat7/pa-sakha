import {
  awaitsReply,
  CHAT_PAGE,
  type CloudSaid,
  clientId,
  type DeviceFile,
  dayDivider,
  decisionText,
  keepLooking,
  LiveError,
  type LiveVoice,
  type LiveWords,
  NOT_COMING,
  plainText,
  readAlong,
  readReply,
  reportConsent,
  reportReasons,
  type Schemas,
  STILL_COMING,
  sentAt,
  type VoiceClock,
  voiceClock,
  withEarlier,
} from '@pa-sakha/ts-core'
import { useCallback, useEffect, useRef, useState } from 'react'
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
import { AccentFill, Breathing, Rise } from './Backdrop'
import { ApprovalCard, Button, QuestionCard } from './components'
import { Icon } from './Icon'
import { LinkSheet, ReplyText } from './ReplyText'
import { Sources } from './Sources'
import type { Session } from './session'
import { useTheme } from './theme'
import { LivePill } from './voice/LivePill'
import { type Clip, type Recording, record } from './voice/listen'
import { replyOver, type Source, type Streamed, wordsOf } from './voice/live'
import { openVoice, type Speaking, speak } from './voice/speak'
import type { LightState } from './voice/Wave'

export type ChatSession = Pick<
  Session,
  | 'conversation'
  | 'say'
  | 'approvals'
  | 'decide'
  | 'questions'
  | 'answer'
  | 'debugSharing'
  | 'reportReply'
  | 'withdrawReplyReport'
  | 'correct'
  | 'deleteFact'
> & {
  cloudSpeech?: (text: string, signal?: AbortSignal, waiting?: boolean) => Promise<CloudSaid>
  words?: (file: DeviceFile) => Promise<Schemas['WordsOut']>
  voice?: (file: DeviceFile, id?: string) => Promise<Schemas['VoiceOut']>
  timings?: (clock: VoiceClock) => void
  /** The live voice socket when this phone has it on, else null (`Session.live`). */
  live?: () => Promise<LiveVoice | null>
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

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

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
  const [messages, setMessages] = useState<Schemas['MessageOut'][]>([])
  const [cards, setCards] = useState<Schemas['ActionCard'][]>([])
  const [asked, setAsked] = useState<Schemas['QuestionCard'][]>([])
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
  const quiet = useCallback(() => {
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

  // Dictation
  const [dictating, setDictating] = useState(false)
  const dictationRec = useRef<Recording | null>(null)

  // Attachments modal
  const [attachModal, setAttachModal] = useState(false)
  const [fileToKeep, setFileToKeep] = useState<DeviceFile | null>(null)
  const [fileMine, setFileMine] = useState(false)
  const [linkToKeep, setLinkToKeep] = useState('')

  const scroll = useRef<ScrollView>(null)
  const unsent = useRef<{ said: string; id: string } | null>(null)
  // Which send is the current one: a turn spoken over a reply still being written takes over,
  // and the send it replaced ends with no error, no words put back and nothing shown.
  const sends = useRef(0)

  const load = useCallback(async () => {
    try {
      const [log, pending, questions] = await Promise.all([
        session.conversation(),
        session.approvals(),
        session.questions(),
      ])
      setMessages((held) => withEarlier(held, log))
      setMore((known) => known ?? log.length >= CHAT_PAGE)
      setCards(pending)
      setAsked(questions)
      setLoaded(true)
    } catch (e) {
      setError(message(e))
    }

    if (session.today) {
      try {
        const today = await session.today()
        const count = today.items.length
        setTodayOpenCount(count)
        if (count > 0) {
          const firstEvent = today.events[0]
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

  const shown = async (turn: Schemas['TurnOut'] | null) => {
    if (turn?.disclosure) setDisclosure(turn.disclosure)
    setCitations(turn?.citations ?? [])
    await load()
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
      await shown(await session.answer(card.id, chosen, other, skip))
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
    quiet()
    if (timing) timingRef.current = timing
    const timed = () => {
      if (timing) session.timings?.(timing)
    }
    if (live) {
      setLiveState('thinking')
      const cloud = session.cloudSpeech
        ? (t: string, sig: AbortSignal, waiting?: boolean) =>
            session.cloudSpeech?.(t, sig, waiting) ?? Promise.resolve({ audio: null, off: true })
        : undefined
      voiceQueue = openVoice(
        () => {
          timing?.mark('sounded_ms')
          wordBeatRef.current?.()
        },
        () => {
          timing?.mark('total_ms')
          timed()
          if (speakingRef.current === voiceQueue) speakingRef.current = null
          setLiveState(undefined)
        },
        undefined,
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
      const turn = source ? await source.reply(show) : await session.say(said, show, id, live)
      if (!current()) return // its reply is stored, and shown when the chat loads
      unsent.current = null
      if (live && turn?.reply && readHandler) {
        readHandler.end(plainText(readReply(turn.reply)))
      }
      // No more sentences: once the last is said, Live listens again. Without this the pill
      // stayed on Speaking after the first reply and never listened again.
      voiceQueue?.close()
      if (!voiceQueue) {
        timing?.mark('total_ms')
        timed()
      }
      await shown(turn)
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
    try {
      let clip = clipFile
      let more: DeviceFile[] = []
      const socket = liveVoice.current
      if (said && socket) {
        timing.over('socket')
        let heard: LiveWords | undefined
        try {
          heard = await said.end(true)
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
          await send(words, timing, replyOver(socket, said.id, heard.text, true))
          return
        }
      }
      let transcript = ''
      if (earlyPromise) {
        transcript = ((await earlyPromise) ?? '').trim()
      }
      if (!transcript && clip) {
        if (session.words) {
          const res = await session.words(clip)
          // A dump longer than one clip: the rest of it, in order.
          const after = await wordsOf(more, session.words)
          transcript = [res.transcript.trim(), after].filter(Boolean).join(' ')
        } else if (session.voice) {
          const res = await session.voice(clip)
          transcript = res.transcript.trim()
        }
      }
      if (transcript) {
        timing.mark('heard_ms')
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
      dictationRec.current?.finish()
      dictationRec.current = null
      setDictating(false)
      return
    }
    if (!session.words) return
    setDictating(true)
    try {
      const rec = await record(
        () => {},
        async (clip: Clip) => {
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
      dictationRec.current = rec
    } catch {
      setDictating(false)
    }
  }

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

  /** Reads one reply aloud, after stopping any voice already speaking; a second tap on the
   * reply being read stops it. */
  const readAloud = (id: string, replyText: string) => {
    const again = readingId === id
    quiet()
    if (again) return
    const cloud = session.cloudSpeech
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

  const saveFileAttachment = async () => {
    if (!fileToKeep || !session.keep) return
    try {
      await session.keep(fileToKeep, fileMine)
      setFileToKeep(null)
      setReportStatus(`Kept ${fileToKeep.name}.`)
    } catch (e) {
      setError(message(e))
    }
  }

  const saveLinkAttachment = async () => {
    const url = linkToKeep.trim()
    if (!url || !session.keepLink) return
    try {
      await session.keepLink(url)
      setLinkToKeep('')
      setAttachModal(false)
      setReportStatus('Page kept.')
    } catch (e) {
      setError(message(e))
    }
  }

  const last = messages.at(-1)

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
          hitSlop={8}
          style={{
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <Icon name="menu" size={24} color={color.text} />
        </Pressable>

        <Text style={{ color: color.text, fontSize: font.size.lg, fontWeight: '600' }}>Sakha</Text>

        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Today's plan"
          onPress={onOpenToday}
          hitSlop={8}
          style={{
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
        contentContainerStyle={{ padding: space.lg, gap: space.md }}
        onContentSizeChange={() => {
          if (!reading.current) scroll.current?.scrollToEnd({ animated: false })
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
        {messages.map((m, index) => {
          const mine = m.role === 'user'
          const prev = messages[index - 1]
          const showDivider = !prev || dayDivider(m.at) !== dayDivider(prev.at)
          const dividerLabel = dayDivider(m.at)

          return (
            <Rise key={m.id}>
              <View style={{ gap: space.sm }}>
                {showDivider && dividerLabel ? (
                  <View style={{ alignItems: 'center', marginVertical: space.sm }}>
                    <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                      {dividerLabel}
                    </Text>
                  </View>
                ) : null}

                {mine ? (
                  /* 3.2 User message bubble: right aligned in surfaceMuted with radius.lg */
                  <Pressable
                    accessibilityLabel={`You: ${m.text}`}
                    onLongPress={() => setShowTimeId((cur) => (cur === m.id ? null : m.id))}
                    style={{
                      alignSelf: 'flex-end',
                      maxWidth: '82%',
                      backgroundColor: color.surfaceMuted,
                      borderRadius: radius.lg,
                      paddingHorizontal: space.lg,
                      paddingVertical: space.md,
                      gap: space.xs,
                    }}
                  >
                    <Text
                      style={{
                        color: color.text,
                        fontSize: font.size.md,
                        lineHeight: font.size.md * font.lineHeight,
                      }}
                    >
                      {m.text}
                    </Text>
                    {showTimeId === m.id ? (
                      <Text
                        style={{
                          color: color.textMuted,
                          fontSize: font.size.sm,
                          alignSelf: 'flex-end',
                        }}
                      >
                        {sentAt(m.at)}
                      </Text>
                    ) : null}
                  </Pressable>
                ) : (
                  /* 3.2 Sakha reply: plain text across width, no bubble */
                  <Pressable
                    accessibilityLabel={`Sakha: ${plainText(readReply(m.text))}`}
                    onLongPress={() => {
                      setShowTimeId((cur) => (cur === m.id ? null : m.id))
                      setShowActionsId((cur) => (cur === m.id ? null : m.id))
                    }}
                    style={{
                      width: '100%',
                      paddingVertical: space.xs,
                      gap: space.xs,
                    }}
                  >
                    {m.kind === 'chat:late' ? (
                      <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                        Answered later
                      </Text>
                    ) : null}
                    <ReplyText text={m.text} onLink={setOpening} />
                    {showTimeId === m.id ? (
                      <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                        {sentAt(m.at)}
                      </Text>
                    ) : null}

                    {/* 3.2 Action row: small icon buttons under latest reply only, or on long press */}
                    {(() => {
                      const lastReply = [...messages]
                        .reverse()
                        .find((item) => item.role === 'assistant')
                      const isLatestReply = m.id === lastReply?.id
                      const showActions = isLatestReply || showActionsId === m.id
                      if (!showActions) return null
                      return (
                        <View
                          style={{
                            flexDirection: 'row',
                            gap: space.md,
                            alignItems: 'center',
                            marginTop: space.xs,
                          }}
                        >
                          <Pressable
                            accessibilityRole="button"
                            accessibilityLabel="Copy reply"
                            onPress={() => copyReply(plainText(readReply(m.text)))}
                            hitSlop={8}
                            style={{
                              padding: space.xs,
                              borderRadius: radius.sm,
                              alignItems: 'center',
                              justifyContent: 'center',
                            }}
                          >
                            <Icon name="copy" size={16} color={color.textMuted} />
                          </Pressable>

                          {(() => {
                            const used = m === last ? shownCitations : (m.citations ?? [])
                            if (!used.length) return null
                            return (
                              <Pressable
                                accessibilityRole="button"
                                accessibilityLabel="Sources"
                                onPress={() => setSources(used)}
                                hitSlop={8}
                                style={{
                                  padding: space.xs,
                                  borderRadius: radius.sm,
                                  alignItems: 'center',
                                  justifyContent: 'center',
                                }}
                              >
                                <Icon name="book" size={16} color={color.textMuted} />
                              </Pressable>
                            )
                          })()}

                          <Pressable
                            accessibilityRole="button"
                            accessibilityLabel={readingId === m.id ? 'Stop reading' : 'Read aloud'}
                            onPress={() => readAloud(m.id, plainText(readReply(m.text)))}
                            hitSlop={8}
                            style={{
                              padding: space.xs,
                              borderRadius: radius.sm,
                              alignItems: 'center',
                              justifyContent: 'center',
                            }}
                          >
                            <Icon
                              name={readingId === m.id ? 'x' : 'volume'}
                              size={16}
                              color={readingId === m.id ? color.accent : color.textMuted}
                            />
                          </Pressable>

                          {reported.includes(m.id) ? (
                            <Pressable
                              accessibilityRole="button"
                              accessibilityLabel={`Withdraw report for Sakha reply: ${m.text.slice(0, 60)}`}
                              onPress={() => void withdrawReport(m.id)}
                              hitSlop={8}
                              style={{
                                padding: space.xs,
                                borderRadius: radius.sm,
                                alignItems: 'center',
                                justifyContent: 'center',
                              }}
                            >
                              <Icon name="check" size={16} color={color.accent} />
                            </Pressable>
                          ) : (
                            <Pressable
                              accessibilityRole="button"
                              accessibilityLabel={`Report Sakha reply: ${m.text.slice(0, 60)}`}
                              onPress={() => openReport(m.id)}
                              hitSlop={8}
                              style={{
                                padding: space.xs,
                                borderRadius: radius.sm,
                                alignItems: 'center',
                                justifyContent: 'center',
                              }}
                            >
                              <Icon name="flag" size={16} color={color.textMuted} />
                            </Pressable>
                          )}
                        </View>
                      )
                    })()}
                  </Pressable>
                )}
              </View>
            </Rise>
          )
        })}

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

        {waiting && last?.role === 'user' ? (
          <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
            {gaveUp ? NOT_COMING : STILL_COMING}
          </Text>
        ) : null}

        {/* Question Cards */}
        {asked.map((card) => (
          <QuestionCard
            key={card.id}
            card={card}
            busy={busy}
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
              gap: space.md,
            }}
          >
            <Text style={{ color: color.text, fontSize: font.size.lg, fontWeight: '700' }}>
              Add to Sakha
            </Text>
            <Button variant="secondary" label="Document" onPress={() => void pickAttachment()} />
            <Button variant="secondary" label="Photo" onPress={() => void pickAttachment()} />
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
              disabled={!linkToKeep.trim()}
              onPress={() => void saveLinkAttachment()}
            />
            <Button variant="quiet" label="Cancel" onPress={() => setAttachModal(false)} />
          </View>
        </View>
      </Modal>

      {/* Confirmation when file chosen */}
      {fileToKeep ? (
        <Modal visible transparent animationType="slide">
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
              <View style={{ flexDirection: 'row', gap: space.sm }}>
                <Button variant="secondary" label="Cancel" onPress={() => setFileToKeep(null)} />
                <Button label="Keep" onPress={() => void saveFileAttachment()} />
              </View>
            </View>
          </View>
        </Modal>
      ) : null}

      {/* 3.3 The Composer or 3.4 Live Floating Pill */}
      {live ? (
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
              onPress={() => setAttachModal(true)}
              style={{
                width: 36,
                height: 36,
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
                width: 36,
                height: 36,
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
                style={{
                  width: 36,
                  height: 36,
                  borderRadius: radius.pill,
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <AccentFill radius={18} />
                <Icon name="arrow-up" size={18} color={color.accentText} />
              </Pressable>
            ) : (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Live"
                onPress={() => setLive(true)}
                style={{
                  width: 36,
                  height: 36,
                  borderRadius: radius.pill,
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <AccentFill radius={18} />
                <Breathing size={36} />
                <Icon name="audio-lines" size={18} color={color.accentText} />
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
            {notice || 'Sakha is an AI assistant, not a person.'}
          </Text>
        </View>
      )}
    </View>
  )
}
