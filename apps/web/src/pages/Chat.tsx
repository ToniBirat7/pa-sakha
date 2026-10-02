import { awaitsReply, keepLooking, STILL_COMING } from '@pa-sakha/ts-core'
import { ApprovalCard, Button, QuestionCard } from '@pa-sakha/ui'
import { type KeyboardEvent, useCallback, useEffect, useRef, useState } from 'react'
import { api, errorText, must, type Schemas, sendOnce, zone } from '../api'

type Message = Schemas['MessageOut']
type Card = Schemas['ActionCard']
type Citation = Schemas['CitationOut']
type Asked = Schemas['QuestionCard']
type Turn = Schemas['TurnOut']

const showing = () => document.visibilityState !== 'hidden'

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

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [loaded, setLoaded] = useState(false)
  const [pending, setPending] = useState<Card[]>([])
  const [asked, setAsked] = useState<Asked[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [disclosure, setDisclosure] = useState('')
  const [citations, setCitations] = useState<Citation[]>([])
  const end = useRef<HTMLDivElement>(null)

  const load = useCallback(async () => {
    try {
      const [log, cards, questions] = await Promise.all([
        must(api.GET('/v1/chat')),
        must(api.GET('/v1/approvals')),
        must(api.GET('/v1/questions')),
      ])
      setMessages(log)
      setPending(cards)
      setAsked(questions)
      setLoaded(true)
    } catch (e) {
      setError(errorText(e))
    }
  }, [])

  // On arrival, and again whenever the page comes back in front.
  const inFront = useShowing()
  useEffect(() => {
    if (inFront) void load()
  }, [inFront, load])

  // A message held while every model was busy, or left without a reply by a crash or a deploy,
  // is answered later (a `chat:late` message); the API keeps trying for half an hour, so the
  // page looks again until then, less often as time passes and not at all while hidden.
  const waiting = !busy && awaitsReply(messages)
  useEffect(() => {
    if (waiting && inFront) return keepLooking(load)
  }, [waiting, inFront, load])

  // biome-ignore lint/correctness/useExhaustiveDependencies: scroll to the newest message when the list changes
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [messages])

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
    try {
      // A dropped connection sends the same id again, so it is still one message.
      const turn = await sendOnce((id) =>
        must(api.POST('/v1/chat', { body: { text: said, timezone: zone, id } })),
      )
      await shown(turn)
      setText('')
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const decide = async (card: Card, approve: boolean) => {
    try {
      const params = { path: { approval_id: card.id } }
      await must(
        api.POST('/v1/approvals/{approval_id}', { params, body: { approve, timezone: zone } }),
      )
      await load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  const onKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void send()
    }
  }

  const last = messages.at(-1)
  return (
    <>
      <h1 className="app-title">Chat</h1>
      {pending.map((card) => (
        <ApprovalCard
          key={card.id}
          tool={card.tool}
          args={card.args}
          provenance={card.provenance}
          names={card.names}
          reason={card.reason}
          tainted={card.tainted}
          onApprove={() => void decide(card, true)}
          onReject={() => void decide(card, false)}
        />
      ))}
      <ol className="chat-log" aria-label="Conversation">
        {loaded && messages.length === 0 ? (
          <li className="ps-muted">Ask about your day, or tell Sakha what you need.</li>
        ) : null}
        {messages.map((m) => (
          <li
            key={m.id}
            className={`chat-bubble chat-${m.role === 'user' ? 'user' : 'sakha'}${m.crisis ? ' chat-crisis' : ''}`}
          >
            <span className="app-visually-hidden">{m.role === 'user' ? 'You' : 'Sakha'}: </span>
            {m.kind === 'chat:late' ? <p className="ps-muted ps-small">Answered later</p> : null}
            <p>{m.text}</p>
            {m === last && m.role !== 'user' && citations.length ? (
              <p className="ps-muted ps-small">
                From what you told me:{' '}
                {citations.map((c) => `${c.subject} ${c.predicate} ${c.value}`).join('; ')}
              </p>
            ) : null}
          </li>
        ))}
      </ol>
      {waiting && last?.role === 'user' ? (
        <p className="ps-muted ps-small">{STILL_COMING}</p>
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
      <div ref={end} />
      {disclosure ? <p className="ps-muted ps-small">{disclosure}</p> : null}
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
      <div className="ps-capture chat-composer">
        <textarea
          aria-label="Message"
          className="ps-capture-input"
          placeholder="Message Sakha"
          rows={2}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKey}
        />
        <Button onClick={() => void send()} disabled={busy || !text.trim()}>
          {busy ? 'Thinking' : 'Send'}
        </Button>
      </div>
    </>
  )
}
