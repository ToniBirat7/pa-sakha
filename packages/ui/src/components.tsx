import { type ButtonHTMLAttributes, type KeyboardEvent, type ReactNode, useState } from 'react'

type Tone = 'neutral' | 'accent' | 'success' | 'warning' | 'danger'

export function Button({
  variant = 'primary',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost'
}) {
  return (
    <button type="button" className={`ps-button ps-button-${variant} ${className}`} {...props} />
  )
}

export function Badge({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`ps-badge ps-tone-${tone}`}>{children}</span>
}

export function Card({
  title,
  tone = 'neutral',
  actions,
  children,
  label,
}: {
  title?: ReactNode
  tone?: Tone
  actions?: ReactNode
  children: ReactNode
  label?: string
}) {
  return (
    <section className={`ps-card ps-card-${tone}`} aria-label={label}>
      {title ? <h2 className="ps-card-title">{title}</h2> : null}
      <div className="ps-card-body">{children}</div>
      {actions ? <div className="ps-card-actions">{actions}</div> : null}
    </section>
  )
}

/** The capture pill: say anything, Sakha sorts it. Enter sends, Shift+Enter adds a line. */
export function CapturePill({
  onSubmit,
  placeholder = 'Dump anything: tasks, promises, ideas...',
  busy = false,
  label = 'Capture',
}: {
  onSubmit: (text: string) => void | Promise<void>
  placeholder?: string
  busy?: boolean
  label?: string
}) {
  const [text, setText] = useState('')
  const send = async () => {
    const value = text.trim()
    if (!value || busy) return
    try {
      await onSubmit(value)
      setText('')
    } catch {
      // The caller showed why; the words stay so they can be sent again.
    }
  }
  const onKey = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void send()
    }
  }
  return (
    <div className="ps-capture">
      <textarea
        aria-label={label}
        className="ps-capture-input"
        placeholder={placeholder}
        rows={2}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKey}
      />
      <Button onClick={() => void send()} disabled={busy || !text.trim()}>
        {busy ? 'Saving' : 'Send'}
      </Button>
    </div>
  )
}

export type Priority = { item_id?: string | null; title: string; why?: string }

export function RitualCard({
  kind,
  text,
  priorities,
  accepted,
  onAccept,
}: {
  kind: string
  text: string
  priorities: Priority[]
  accepted: boolean
  onAccept?: () => void
}) {
  const [heading, ...rest] = text.split('\n')
  const title = { morning: 'Morning plan', evening: 'Evening check-in', weekly: 'Weekly review' }
  return (
    <Card
      label={title[kind as keyof typeof title] ?? kind}
      title={title[kind as keyof typeof title] ?? kind}
      tone="accent"
      actions={
        kind === 'morning' && onAccept && priorities.length ? (
          accepted ? (
            <Badge tone="success">Accepted</Badge>
          ) : (
            <Button onClick={onAccept}>Accept plan</Button>
          )
        ) : null
      }
    >
      <p className="ps-muted">{heading}</p>
      {priorities.length ? (
        <ol className="ps-priorities">
          {priorities.map((p) => (
            <li key={p.item_id ?? p.title}>
              <span>{p.title}</span>
              {p.why ? <span className="ps-muted"> {p.why}</span> : null}
            </li>
          ))}
        </ol>
      ) : (
        rest.map((line) => <p key={line}>{line}</p>)
      )}
    </Card>
  )
}

/** ADR 0010: the exact tool and arguments, with the ones from content the user did not write
 * marked, and one tap to approve or reject. An id is shown as what the API says it stands for
 * (`names`: a goal, an item, a fact). */
export function ApprovalCard({
  tool,
  args,
  provenance,
  names,
  reason,
  tainted,
  onApprove,
  onReject,
}: {
  tool: string
  args: Record<string, unknown>
  provenance: Record<string, string>
  names?: Record<string, string> | undefined
  reason: string
  tainted: boolean
  onApprove: () => void
  onReject: () => void
}) {
  return (
    <Card
      label={`Approve ${tool}`}
      title={`Approve: ${tool.replaceAll('_', ' ')}`}
      tone={tainted ? 'warning' : 'neutral'}
      actions={
        <>
          <Button onClick={onApprove}>Approve</Button>
          <Button variant="secondary" onClick={onReject}>
            Reject
          </Button>
        </>
      }
    >
      <p className="ps-muted">{reason}</p>
      <dl className="ps-args">
        {Object.entries(args).map(([key, value]) => (
          <div key={key}>
            <dt>
              {key}
              {provenance[key] === 'untrusted' ? (
                <Badge tone="warning">from content you did not write</Badge>
              ) : null}
            </dt>
            <dd>{names?.[key] ?? String(value)}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}

export function ItemRow({
  title,
  meta,
  onDone,
  onDrop,
  onSnooze,
}: {
  title: string
  meta?: string
  onDone?: () => void
  onDrop?: () => void
  onSnooze?: () => void
}) {
  return (
    <li className="ps-item">
      <div className="ps-item-text">
        <div>{title}</div>
        {meta ? <div className="ps-muted ps-small">{meta}</div> : null}
      </div>
      <div className="ps-item-actions">
        {onDone ? (
          <Button variant="secondary" onClick={onDone} aria-label={`Done: ${title}`}>
            Done
          </Button>
        ) : null}
        {onSnooze ? (
          <Button variant="ghost" onClick={onSnooze} aria-label={`Snooze: ${title}`}>
            Later
          </Button>
        ) : null}
        {onDrop ? (
          <Button variant="ghost" onClick={onDrop} aria-label={`Drop: ${title}`}>
            Drop
          </Button>
        ) : null}
      </div>
    </li>
  )
}

export type FactRowProps = {
  subject: string
  predicate: string
  value: string
  status: string
  sensitive: boolean
  onWhy: () => void
  onCorrect: (value: string) => void
  onDelete: () => void
  onConfirm?: () => void
}

/** One remembered fact with correct, delete, why, and confirm when it is only a guess. */
export function FactRow(props: FactRowProps) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(props.value)
  const label = `${props.subject}, ${props.predicate}`
  return (
    <li className="ps-fact">
      <div className="ps-fact-text">
        <span className="ps-muted">{label}: </span>
        {editing ? (
          <input
            aria-label={`Correct ${label}`}
            className="ps-input"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
        ) : (
          <strong>{props.value}</strong>
        )}
        {props.sensitive ? <Badge tone="warning">sensitive</Badge> : null}
        {props.status === 'conflict' ? <Badge tone="danger">conflict</Badge> : null}
      </div>
      <div className="ps-item-actions">
        {editing ? (
          <>
            <Button
              onClick={() => {
                props.onCorrect(draft)
                setEditing(false)
              }}
            >
              Save
            </Button>
            <Button variant="ghost" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </>
        ) : (
          <>
            {props.onConfirm ? (
              <Button onClick={props.onConfirm} aria-label={`Confirm ${label}`}>
                Right
              </Button>
            ) : null}
            <Button variant="ghost" onClick={props.onWhy} aria-label={`Why ${label}`}>
              Why
            </Button>
            <Button
              variant="ghost"
              onClick={() => setEditing(true)}
              aria-label={`Correct ${label}`}
            >
              Correct
            </Button>
            <Button variant="danger" onClick={props.onDelete} aria-label={`Delete ${label}`}>
              Delete
            </Button>
          </>
        )}
      </div>
    </li>
  )
}
