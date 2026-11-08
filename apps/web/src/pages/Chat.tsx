import {
  awaitsReply,
  CHAT_PAGE,
  dayDivider,
  decisionText,
  keepLooking,
  plainText,
  readReply,
  reportConsent,
  reportReasons,
  sentAt,
  taskFor,
  waitingLine,
  watchTurn,
  withEarlier,
  workLine,
} from '@pa-sakha/ts-core'
import { ApprovalCard, Button, QuestionCard, sends } from '@pa-sakha/ui'
import { Fragment, type KeyboardEvent, useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, api, clientId, errorText, must, type Schemas, sendOnce, zone } from '../api'
import { VOICE_UPDATED } from '../voice/VoiceHome'
import { LinkSheet, ReplyText } from './ReplyText'
import { Sources } from './Sources'

type Message = Schemas['MessageOut']
type Card = Schemas['ActionCard']
type Citation = Schemas['CitationOut']
type Asked = Schemas['QuestionCard']
type Turn = Schemas['TurnOut']
type ReportReason = Schemas['ReportIn']['reason']

const showing = () => document.visibilityState !== 'hidden'

/** Devanagari is said as Devanagari by a screen reader only when the text says what it is;
 * whether it is Nepali or Hindi is not known here, so only the script is named. */
const scriptOf = (text: string) => (/[\u0900-\u097F]/.test(text) ? 'und-Deva' : undefined)

/** Whether the page is in front; a hidden tab asks the API nothing. */
function useShowing(): boolean {
  const [shown, setShown] = useState(showing)
  useEffect(() => {
    const changed = () => setShown(showing())
    document.addEventListener('visibilitychange', changed)
    return () => document.removeEventListener('visibilitychange', changed)
  }, [])
  return shown
}

/** The conversation, home of the app. `onLive` opens the voice home by a tap (report 39 section
 * 3.3: with nothing typed, the composer's last button is Live; with text, it is Send). */
export function Chat({ onLive }: { onLive?: () => void } = {}) {
  const [messages, setMessages] = useState<Message[]>([])
  const [loaded, setLoaded] = useState(false)
  // Whether there is more of the conversation further back than what is shown (report 29, G9).
  const [more, setMore] = useState<boolean | null>(null)
  const [pending, setPending] = useState<Card[]>([])
  const [asked, setAsked] = useState<Asked[]>([])
  // The work Sakha does beside the conversation, for the line under a message a task answers.
  const [tasks, setTasks] = useState<Schemas['TaskOut'][]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  // The message on its way and the reply as far as it has been written: shown until the
  // conversation is read again, which has both.
  const [sent, setSent] = useState('')
  const [writing, setWriting] = useState('')
  // The address of a link in a reply that was tapped, shown before it opens.
  const [opening, setOpening] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [reported, setReported] = useState<string[]>([])
  const [reporting, setReporting] = useState<string | null>(null)
  const [sources, setSources] = useState<Citation[] | null>(null)
  const [reason, setReason] = useState<ReportReason | ''>('')
  const [note, setNote] = useState('')
  const [reportBusy, setReportBusy] = useState(false)
  const [reportError, setReportError] = useState('')
  const [reportStatus, setReportStatus] = useState('')
  // The card being decided, and how the last decision ended: a card that only disappears
  // looks the same whether its action ran or failed (report 29, C6).
  const [deciding, setDeciding] = useState('')
  const [settled, setSettled] = useState('')
  const [disclosure, setDisclosure] = useState('')
  const [citations, setCitations] = useState<Citation[]>([])
  const end = useRef<HTMLDivElement>(null)
  const firstReportReason = useRef<HTMLInputElement>(null)
  const heard = useRef<string | null>(null) // the last message when the page opened
  const unsent = useRef<{ said: string; id: string } | null>(null)

  const loadFailed = useRef(false)
  const load = useCallback(async () => {
    try {
      const [log, cards, questions, listed] = await Promise.all([
        must(api.GET('/v1/chat')),
        must(api.GET('/v1/approvals')),
        must(api.GET('/v1/questions')),
        must(api.GET('/v1/tasks')),
      ])
      setTasks(listed)
      // What was already there when the page opened is not news to a screen reader.
      if (heard.current === null) heard.current = log.at(-1)?.id ?? ''
      setMessages((held) => withEarlier(held, log))
      setMore((known) => known ?? log.length >= CHAT_PAGE)
      setPending(cards)
      setAsked(questions)
      setLoaded(true)
      // A look that failed said so; the next that works takes its word back (and only its
      // own: a send's error stays until the next send).
      if (loadFailed.current) {
        loadFailed.current = false
        setError('')
      }
    } catch (e) {
      loadFailed.current = true
      setError(errorText(e))
    }
  }, [])

  // On arrival, and again whenever the page comes back in front or a voice turn finishes.
  const inFront = useShowing()
  useEffect(() => {
    if (inFront) void load()
  }, [inFront, load])

  useEffect(() => {
    const refreshFromVoice = () => void load()
    window.addEventListener(VOICE_UPDATED, refreshFromVoice)
    return () => window.removeEventListener(VOICE_UPDATED, refreshFromVoice)
  }, [load])

  useEffect(() => {
    let current = true
    void must(api.GET('/v1/me/debug')).then(
      (sharing) => {
        if (current) setReported(sharing.reports.map((report) => report.message_id))
      },
      () => {},
    )
    return () => {
      current = false
    }
  }, [])

  // The sheet takes focus when it opens and gives it back to the reply's Report button.
  const reportFrom = useRef<HTMLElement | null>(null)
  useEffect(() => {
    if (reporting) {
      const from = document.activeElement
      reportFrom.current = from instanceof HTMLElement ? from : null
      firstReportReason.current?.focus()
      return
    }
    if (reportFrom.current?.isConnected) reportFrom.current.focus()
    reportFrom.current = null
  }, [reporting])

  // A message held while every model was busy, or left without a reply by a crash or a deploy,
  // is answered later (a `chat:late` message); the API keeps trying for half an hour, so the
  // page looks again until then, less often as time passes and not at all while hidden.
  const waiting = !busy && awaitsReply(messages)
  const work = workLine(tasks)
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

  const earlier = async () => {
    const first = messages[0]
    if (!first) return
    setError('')
    try {
      const older = await must(api.GET('/v1/chat', { params: { query: { before: first.id } } }))
      setMessages((held) => [...older.filter((m) => !held.some((h) => h.id === m.id)), ...held])
      setMore(older.length >= CHAT_PAGE)
    } catch (e) {
      setError(errorText(e))
    }
  }

  const newest = messages.at(-1)?.id
  // biome-ignore lint/correctness/useExhaustiveDependencies: scroll to the newest message when one arrives or the reply grows, not when earlier ones are read
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [newest, sent, writing])

  const shown = async (turn: Turn | null | undefined) => {
    if (turn?.disclosure) setDisclosure(turn.disclosure)
    setCitations(turn?.citations ?? [])
    await load()
  }

  // What the person picks on a card is their next message: Sakha's reply comes back with it.
  const answer = async (card: Asked, chosen: string[], other: string | null, skip = false) => {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const body = { answers: [{ id: card.id, chosen, other, skip }], timezone: zone }
      await shown((await must(api.POST('/v1/questions/answers', { body }))).turn)
    } catch (e) {
      setError(errorText(e))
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
      // A dropped connection sends the same id again, so it is still one message. A turn
      // that broke returns nothing: its message is kept, and the page looks for the answer.
      const turn = await sendOnce(
        async (id) => {
          const body = { text: said, timezone: zone, id }
          const stream = await must(api.POST('/v1/chat/stream', { body, parseAs: 'stream' }))
          if (!stream) throw new ApiError(502, 'Something went wrong. Try again.')
          return watchTurn(stream, setWriting)
        },
        800,
        id,
      )
      unsent.current = null
      await shown(turn)
    } catch (e) {
      setError(errorText(e))
      unsent.current = { said, id }
      setText((now) => now || said) // what was typed meanwhile is not written over
      void load() // the message may have been stored, and may be answered already
    } finally {
      setSent('')
      setWriting('')
      setBusy(false)
    }
  }

  const decide = async (card: Card, approve: boolean) => {
    if (deciding) return
    setDeciding(card.id)
    setError('')
    setSettled('')
    try {
      const params = { path: { approval_id: card.id } }
      const outcome = await must(
        api.POST('/v1/approvals/{approval_id}', { params, body: { approve, timezone: zone } }),
      )
      setSettled(decisionText(outcome.status, approve))
      await load()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setDeciding('')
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
      await must(
        api.POST('/v1/chat/{message_id}/report', {
          params: { path: { message_id: reporting } },
          body: { reason, ...(note.trim() ? { note: note.trim() } : {}) },
        }),
      )
      setReported((held) => [...new Set([...held, reporting])])
      setReporting(null)
      setReportStatus('Reported.')
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setReported((held) => [...new Set([...held, reporting])])
        setReporting(null)
        setReportStatus('This reply was already reported.')
      } else {
        setReportError(
          e instanceof ApiError && e.status === 404
            ? 'Reply not found.'
            : 'Could not send report. Try again.',
        )
      }
    } finally {
      setReportBusy(false)
    }
  }

  const withdrawReport = async (id: string) => {
    setReportError('')
    setReportStatus('')
    try {
      await must(
        api.DELETE('/v1/chat/{message_id}/report', { params: { path: { message_id: id } } }),
      )
      setReported((held) => held.filter((item) => item !== id))
      setReportStatus('Report withdrawn.')
    } catch (e) {
      setReportError(
        e instanceof ApiError && e.status === 404
          ? 'Report not found.'
          : 'Could not withdraw report. Try again.',
      )
    }
  }

  const onKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (sends(event)) {
      event.preventDefault()
      void send()
    }
  }

  const last = messages.at(-1)
  // A finished reply is read out once. The list itself is not a live region: a reply that
  // is still being written would be read again with every piece (report 29, C8).
  // As text, not markdown: the screen reader read the marks aloud ("asterisk asterisk").
  const news =
    last && last.role !== 'user' && last.id !== heard.current ? plainText(readReply(last.text)) : ''
  return (
    <>
      <h1 className="app-title">Chat</h1>
      <p className="app-visually-hidden" aria-live="polite" data-news>
        {news}
      </p>
      {pending.map((card) => (
        <ApprovalCard
          key={card.id}
          tool={card.tool}
          args={card.args}
          provenance={card.provenance}
          names={card.names}
          reason={card.reason}
          tainted={card.tainted}
          busy={deciding !== ''}
          onApprove={() => void decide(card, true)}
          onReject={() => void decide(card, false)}
        />
      ))}
      {settled ? (
        <p role="status" className="ps-muted">
          {settled}
        </p>
      ) : null}
      {more ? (
        <Button variant="secondary" onClick={() => void earlier()}>
          Earlier messages
        </Button>
      ) : null}
      <ol className="chat-log" aria-label="Conversation">
        {loaded && messages.length === 0 ? (
          <li className="ps-muted">Ask about your day, or tell Sakha what you need.</li>
        ) : null}
        {messages.map((m, i) => {
          const day = dayDivider(m.at)
          const prev = messages[i - 1]
          return (
            <Fragment key={m.id}>
              {!prev || dayDivider(prev.at) !== day ? (
                <li className="chat-day" aria-hidden="true">
                  {day}
                </li>
              ) : null}
              <li
                className={`chat-bubble chat-${m.role === 'user' ? 'user' : 'sakha'}${m.crisis ? ' chat-crisis' : ''}`}
              >
                <span className="app-visually-hidden">
                  {m.role === 'user' ? 'You' : 'Sakha'}
                  {m.crisis ? ', urgent' : ''}:{' '}
                </span>
                {m.kind === 'chat:late' ? (
                  <p className="ps-muted ps-small">Answered later</p>
                ) : null}
                {m.role === 'user' ? (
                  <p lang={scriptOf(m.text)}>{m.text}</p>
                ) : (
                  <ReplyText text={m.text} onLink={setOpening} />
                )}
                <time className="chat-time ps-small" dateTime={m.at}>
                  {sentAt(m.at)}
                </time>
                {(() => {
                  const used = m === last ? shownCitations : (m.citations ?? [])
                  return m.role !== 'user' && used.length ? (
                    <button
                      type="button"
                      className="chat-report-action"
                      onClick={() => setSources(used)}
                    >
                      Sources
                    </button>
                  ) : null
                })()}
                {m.role !== 'user' ? (
                  reported.includes(m.id) ? (
                    <span className="chat-report-action">
                      Reported{' '}
                      <Button variant="secondary" onClick={() => void withdrawReport(m.id)}>
                        Withdraw
                      </Button>
                    </span>
                  ) : (
                    <button
                      type="button"
                      className="chat-report-action"
                      onClick={() => openReport(m.id)}
                      aria-label={`Report Sakha reply: ${plainText(readReply(m.text)).slice(0, 60)}`}
                    >
                      Report
                    </button>
                  )
                ) : null}
              </li>
            </Fragment>
          )
        })}
        {/* Reading the conversation while the turn runs already brings the message back. */}
        {sent && !(last?.role === 'user' && last.text === sent) ? (
          <li className="chat-bubble chat-user">
            <span className="app-visually-hidden">You: </span>
            <p>{sent}</p>
          </li>
        ) : null}
        {writing ? (
          <li className="chat-bubble chat-sakha">
            <span className="app-visually-hidden">Sakha: </span>
            <ReplyText text={writing} final={false} onLink={setOpening} />
          </li>
        ) : null}
      </ol>
      {reportStatus ? <p role="status">{reportStatus}</p> : null}
      {!reporting && reportError ? (
        <p role="alert" className="app-error">
          {reportError}
        </p>
      ) : null}
      {sources ? <Sources citations={sources} onClose={() => setSources(null)} /> : null}
      {opening ? <LinkSheet href={opening} onClose={() => setOpening(null)} /> : null}
      {reporting ? (
        <div className="report-backdrop">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="report-title"
            className="report-sheet"
            onKeyDown={(event) => {
              if (event.key === 'Escape' && !reportBusy) setReporting(null)
              if (event.key !== 'Tab') return
              const focusable = event.currentTarget.querySelectorAll<HTMLElement>(
                'input, textarea, button:not(:disabled)',
              )
              const first = focusable[0]
              const last = focusable[focusable.length - 1]
              if (event.shiftKey && document.activeElement === first) {
                event.preventDefault()
                last?.focus()
              } else if (!event.shiftKey && document.activeElement === last) {
                event.preventDefault()
                first?.focus()
              }
            }}
          >
            <h2 id="report-title">Report this reply</h2>
            <fieldset>
              <legend>Why are you reporting it?</legend>
              {reportReasons.map((item) => (
                <label key={item.value} className="report-choice">
                  <input
                    type="radio"
                    name="report-reason"
                    value={item.value}
                    checked={reason === item.value}
                    onChange={() => setReason(item.value)}
                    ref={item.value === 'offensive' ? firstReportReason : undefined}
                  />
                  {item.label}
                </label>
              ))}
            </fieldset>
            <label htmlFor="report-note">Note (optional)</label>
            <textarea
              id="report-note"
              maxLength={500}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              aria-describedby="report-limit"
            />
            <p id="report-limit">{note.length}/500 characters</p>
            <p>{reportConsent}</p>
            {reportError ? (
              <p role="alert" className="app-error">
                {reportError}
              </p>
            ) : null}
            <div className="report-buttons">
              <Button variant="secondary" onClick={() => setReporting(null)} disabled={reportBusy}>
                Cancel
              </Button>
              <Button onClick={() => void submitReport()} disabled={!reason || reportBusy}>
                Send report
              </Button>
            </div>
          </section>
        </div>
      ) : null}
      {work ? (
        <p className="ps-muted ps-small" aria-live="polite">
          {work}
        </p>
      ) : null}
      {waiting && last?.role === 'user' ? (
        <p className="ps-muted ps-small">{waitingLine(taskFor(tasks, last.id), gaveUp)}</p>
      ) : null}
      {asked.map((card) => (
        <QuestionCard
          key={card.id}
          header={card.header}
          question={card.question}
          options={card.options}
          multi={card.multi}
          tainted={card.tainted}
          busy={busy}
          onAnswer={(chosen, other) => void answer(card, chosen, other)}
          onSkip={() => void answer(card, [], null, true)}
        />
      ))}
      <div className="chat-dock">
        {notice ? <p className="ps-muted ps-small">{notice}</p> : null}
        {error ? (
          <p role="alert" className="app-error">
            {error}
          </p>
        ) : null}
        <div className="ps-capture chat-composer">
          <textarea
            aria-label="Message"
            className="ps-capture-input"
            name="message"
            autoComplete="off"
            placeholder="Message Sakha…"
            rows={2}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKey}
          />
          {onLive && !busy && !text.trim() ? (
            <button type="button" className="chat-live" aria-label="Live" onClick={onLive}>
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M3 12c2-5 3-5 4.5 0s2.5 5 4.5 0 3-5 4.5 0 2 4 4.5 0" />
              </svg>
            </button>
          ) : (
            <Button onClick={() => void send()} disabled={busy || !text.trim()}>
              {busy ? 'Thinking…' : 'Send'}
            </Button>
          )}
        </div>
      </div>
      <div ref={end} />
    </>
  )
}
