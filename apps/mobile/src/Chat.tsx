import {
  awaitsReply,
  CHAT_PAGE,
  clientId,
  decisionText,
  keepLooking,
  NOT_COMING,
  reportConsent,
  reportReasons,
  type Schemas,
  STILL_COMING,
  sentAt,
  withEarlier,
} from '@pa-sakha/ts-core'
import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import { AppState, Modal, Pressable, ScrollView, Text, TextInput, View } from 'react-native'
import { ApprovalCard, Button, QuestionCard } from './components'
import type { Session } from './session'
import { useTheme } from './theme'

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
>

type ReportReason = Schemas['ReportIn']['reason']

/** Whether the app is in front; in the background it asks the API nothing. */
function useInFront(): boolean {
  const [active, setActive] = useState(AppState.currentState !== 'background')
  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => setActive(state === 'active'))
    return () => sub.remove()
  }, [])
  return active
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

function Bubble(props: { mine: boolean; text: string; crisis?: boolean; children?: ReactNode }) {
  const { color, radius, space } = useTheme()
  const { mine } = props
  return (
    <View
      accessibilityLabel={`${mine ? 'You' : 'Sakha'}: ${props.text}`}
      style={{
        alignSelf: mine ? 'flex-end' : 'flex-start',
        maxWidth: '88%',
        backgroundColor: mine ? color.accentFill : color.surface,
        borderColor: props.crisis ? color.danger : color.border,
        borderWidth: 1,
        borderRadius: radius.lg,
        padding: space.md,
        gap: space.xs,
      }}
    >
      {props.children}
    </View>
  )
}

/** Ask Sakha anything: the conversation, actions waiting for approval, and a composer. */
export function Chat({ session }: { session: ChatSession }) {
  const { color, font, radius, space } = useTheme()
  const [messages, setMessages] = useState<Schemas['MessageOut'][]>([])
  const [cards, setCards] = useState<Schemas['ActionCard'][]>([])
  const [asked, setAsked] = useState<Schemas['QuestionCard'][]>([])
  const [loaded, setLoaded] = useState(false)
  // Whether there is more of the conversation further back than what is shown.
  const [more, setMore] = useState<boolean | null>(null)
  const reading = useRef(false) // earlier messages just arrived: the screen stays where it is
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  // The message on its way and the reply as far as it has been written: shown until the
  // conversation is read again, which has both.
  const [sent, setSent] = useState('')
  const [writing, setWriting] = useState('')
  const [error, setError] = useState('')
  const [reported, setReported] = useState<string[]>([])
  const [reporting, setReporting] = useState<string | null>(null)
  const [reason, setReason] = useState<ReportReason | ''>('')
  const [note, setNote] = useState('')
  const [reportBusy, setReportBusy] = useState(false)
  const [reportError, setReportError] = useState('')
  const [reportStatus, setReportStatus] = useState('')
  const [disclosure, setDisclosure] = useState('')
  const [citations, setCitations] = useState<Schemas['CitationOut'][]>([])
  const scroll = useRef<ScrollView>(null)
  const unsent = useRef<{ said: string; id: string } | null>(null) // the last send that failed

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

  // On arrival, and again whenever the app comes back in front.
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

  // A message held while every model was busy, or left without a reply by a crash or a deploy,
  // is answered later (a `chat:late` message); the API keeps trying for half an hour, so the
  // screen looks again until then, less often as time passes and not at all in the background.
  const waiting = !busy && awaitsReply(messages)
  // What the last reply cited and the AI notice, as the conversation read back has them: the
  // turn's own answer carries them only until the screen is loaded again.
  const lastMessage = messages.at(-1)
  // An API older than the client sends neither field: the screen still draws.
  const readBack = lastMessage?.citations ?? []
  const shownCitations = readBack.length ? readBack : citations
  const notice = disclosure || messages.find((m) => m.disclosure)?.disclosure || ''
  const [gaveUp, setGaveUp] = useState(false)
  // Counted from when the owed message was sent, so coming back does not promise anew.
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

  // What the person picks on a card is their next message: Sakha's reply comes back with it.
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

  const send = async () => {
    const said = text.trim()
    if (!said || busy) return
    setBusy(true)
    setError('')
    setSent(said)
    setText('')
    // Words sent again after a failure go under the id they had: the first send may have
    // arrived and its turn may still be running, and a new id would store the message twice.
    const id = unsent.current?.said === said ? unsent.current.id : clientId()
    try {
      const turn = await session.say(said, setWriting, id)
      unsent.current = null
      await shown(turn)
    } catch (e) {
      setError(message(e))
      unsent.current = { said, id }
      setText(said)
    } finally {
      setSent('')
      setWriting('')
      setBusy(false)
    }
  }

  // The card being decided, and how the last decision ended: a card that only disappears
  // looks the same whether its action ran or failed (report 29, C6).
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

  const last = messages.at(-1)
  return (
    <View style={{ flex: 1, backgroundColor: color.bg }}>
      <ScrollView
        ref={scroll}
        accessibilityLabel="Conversation"
        contentContainerStyle={{ padding: space.lg, gap: space.md }}
        onContentSizeChange={() => {
          if (!reading.current) scroll.current?.scrollToEnd({ animated: false })
          reading.current = false
        }}
      >
        <Text
          accessibilityRole="header"
          style={{ color: color.text, fontSize: font.size.xl, fontWeight: '700' }}
        >
          Chat
        </Text>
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
        {loaded && messages.length === 0 ? (
          <Text style={{ color: color.textMuted, fontSize: font.size.md }}>
            Ask about your day, or tell Sakha what you need.
          </Text>
        ) : null}
        {messages.map((m) => {
          const mine = m.role === 'user'
          return (
            <Bubble key={m.id} mine={mine} text={m.text} crisis={m.crisis}>
              {m.kind === 'chat:late' ? (
                <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                  Answered later
                </Text>
              ) : null}
              <Text style={{ color: mine ? color.accentText : color.text, fontSize: font.size.md }}>
                {m.text}
              </Text>
              <Text style={{ color: mine ? color.accentText : color.text, fontSize: font.size.sm }}>
                {sentAt(m.at)}
              </Text>
              {m === last && !mine && shownCitations.length ? (
                <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
                  From what you told me:{' '}
                  {shownCitations.map((c) => `${c.subject} ${c.predicate} ${c.value}`).join('; ')}
                </Text>
              ) : null}
              {!mine ? (
                reported.includes(m.id) ? (
                  <View style={{ gap: space.xs }}>
                    <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>Reported</Text>
                    <Button
                      label="Withdraw"
                      variant="quiet"
                      accessibilityLabel={`Withdraw report for Sakha reply: ${m.text.slice(0, 60)}`}
                      onPress={() => void withdrawReport(m.id)}
                    />
                  </View>
                ) : (
                  <Button
                    label="Report"
                    variant="quiet"
                    accessibilityLabel={`Report Sakha reply: ${m.text.slice(0, 60)}`}
                    onPress={() => openReport(m.id)}
                  />
                )
              ) : null}
            </Bubble>
          )
        })}
        {/* Reading the conversation while the turn runs already brings the message back. */}
        {sent && !(last?.role === 'user' && last.text === sent) ? (
          <Bubble mine text={sent}>
            <Text style={{ color: color.accentText, fontSize: font.size.md }}>{sent}</Text>
          </Bubble>
        ) : null}
        {writing ? (
          <Bubble mine={false} text={writing}>
            <Text style={{ color: color.text, fontSize: font.size.md }}>{writing}</Text>
          </Bubble>
        ) : null}
        {waiting && last?.role === 'user' ? (
          <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
            {gaveUp ? NOT_COMING : STILL_COMING}
          </Text>
        ) : null}
        {asked.map((card) => (
          <QuestionCard
            key={card.id}
            card={card}
            busy={busy}
            onAnswer={(chosen, other) => void answer(card, chosen, other)}
            onSkip={() => void answer(card, [], null, true)}
          />
        ))}
        {notice ? (
          <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>{notice}</Text>
        ) : null}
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
      <View
        style={{
          flexDirection: 'row',
          gap: space.sm,
          padding: space.md,
          borderTopColor: color.border,
          borderTopWidth: 1,
          alignItems: 'flex-end',
        }}
      >
        <TextInput
          accessibilityLabel="Message"
          placeholder="Message Sakha"
          placeholderTextColor={color.textMuted}
          multiline
          value={text}
          onChangeText={setText}
          style={{
            flex: 1,
            minHeight: 44,
            maxHeight: 140,
            color: color.text,
            fontSize: font.size.md,
            borderColor: color.border,
            borderWidth: 1,
            borderRadius: radius.md,
            paddingHorizontal: space.md,
            paddingVertical: space.sm,
          }}
        />
        <Button
          label={busy ? 'Thinking' : 'Send'}
          disabled={busy || !text.trim()}
          onPress={() => void send()}
        />
      </View>
    </View>
  )
}
