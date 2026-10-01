import { ApprovalCard, Button } from '@pa-sakha/ui'
import { type KeyboardEvent, useCallback, useEffect, useRef, useState } from 'react'
import { api, errorText, must, type Schemas, zone } from '../api'

type Message = Schemas['MessageOut']
type Card = Schemas['ActionCard']
type Citation = Schemas['CitationOut']

// A message held while every model was busy is answered later (a `chat:late` message); the
// API keeps trying for half an hour, so the page looks again every few seconds until then.
const LOOK_EVERY_MS = 5_000
const WAIT_MS = 35 * 60_000

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [loaded, setLoaded] = useState(false)
  const [pending, setPending] = useState<Card[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [disclosure, setDisclosure] = useState('')
  const [citations, setCitations] = useState<Citation[]>([])
  const end = useRef<HTMLDivElement>(null)

  const load = useCallback(async () => {
    try {
      const [log, cards] = await Promise.all([
        must(api.GET('/v1/chat')),
        must(api.GET('/v1/approvals')),
      ])
      setMessages(log)
      setPending(cards)
      setLoaded(true)
    } catch (e) {
      setError(errorText(e))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const waiting = messages.at(-1)?.kind === 'held'
  useEffect(() => {
    if (!waiting) return
    const started = Date.now()
    const timer = setInterval(() => {
      if (Date.now() - started > WAIT_MS) clearInterval(timer)
      else void load()
    }, LOOK_EVERY_MS)
    return () => clearInterval(timer)
  }, [waiting, load])

  // biome-ignore lint/correctness/useExhaustiveDependencies: scroll to the newest message when the list changes
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [messages])

  const send = async () => {
    const said = text.trim()
    if (!said || busy) return
    setBusy(true)
    setError('')
    try {
      const turn = await must(api.POST('/v1/chat', { body: { text: said, timezone: zone } }))
      setText('')
      if (turn.disclosure) setDisclosure(turn.disclosure)
      setCitations(turn.citations)
      await load()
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
