import { argLabel, asSentence, factLabel } from '@pa-sakha/ts-core'
import {
  type ComponentPropsWithRef,
  type KeyboardEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from 'react'

type Tone = 'neutral' | 'accent' | 'success' | 'warning' | 'danger'

export function Button({
  variant = 'primary',
  className = '',
  ...props
}: ComponentPropsWithRef<'button'> & {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost'
}) {
  return (
    <button type="button" className={`ps-button ps-button-${variant} ${className}`} {...props} />
  )
}

/** A delete that asks once before it happens: the first press shows what it will do, with a
 * button to go ahead (focused) and one to keep it, which hands focus back. */
export function DeleteButton({
  label,
  warning,
  onDelete,
  disabled,
  children = 'Delete',
  variant = 'danger',
}: {
  label: string
  warning: string
  onDelete: () => void
  disabled?: boolean
  children?: ReactNode
  variant?: 'secondary' | 'danger' | 'ghost'
}) {
  const [asking, setAsking] = useState(false)
  const first = useRef<HTMLButtonElement>(null)
  const sure = useRef<HTMLButtonElement>(null)
  const back = useRef(false)
  useEffect(() => {
    if (asking) sure.current?.focus()
    else if (back.current) first.current?.focus()
    back.current = false
  }, [asking])
  if (!asking)
    return (
      <Button
        ref={first}
        variant={variant}
        disabled={disabled}
        aria-label={`Delete ${label}`}
        onClick={() => setAsking(true)}
      >
        {children}
      </Button>
    )
  return (
    <span className="ps-confirm">
      <span className="ps-small">{warning}</span>
      <Button
        ref={sure}
        variant="danger"
        disabled={disabled}
        aria-label={`Yes, delete ${label}`}
        onClick={() => {
          setAsking(false)
          onDelete()
        }}
      >
        Delete
      </Button>
      <Button
        variant="ghost"
        aria-label={`Keep ${label}`}
        onClick={() => {
          back.current = true
          setAsking(false)
        }}
      >
        Keep
      </Button>
    </span>
  )
}

/** Whether a key press sends what is typed: Enter without Shift, and not the Enter that
 * picks a word while an input method is composing one, as when typing Devanagari from a
 * Latin keyboard (report 29, C8). */
export function sends(event: KeyboardEvent<HTMLElement>): boolean {
  return event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing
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
  placeholder = 'Dump anything: tasks, promises, ideas…',
  busy = false,
  label = 'Capture',
  given = '',
}: {
  onSubmit: (text: string) => void | Promise<void>
  placeholder?: string
  busy?: boolean
  label?: string
  /** Words handed in from outside, such as a kept capture the API refused: they join what
   * is in the box. */
  given?: string
}) {
  const [text, setText] = useState('')
  useEffect(() => {
    if (given) setText((now) => (now.trim() ? `${now.trimEnd()}\n${given}` : given))
  }, [given])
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
    if (sends(event)) {
      event.preventDefault()
      void send()
    }
  }
  return (
    <div className="ps-capture">
      <textarea
        aria-label={label}
        className="ps-capture-input"
        name="capture"
        autoComplete="off"
        placeholder={placeholder}
        rows={2}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKey}
      />
      <Button onClick={() => void send()} disabled={busy || !text.trim()}>
        {busy ? 'Saving…' : 'Send'}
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
        // biome-ignore lint/suspicious/noArrayIndexKey: two lines of a ritual can read the same
        rest.map((line, i) => <p key={`${i}-${line}`}>{line}</p>)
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
  busy = false,
  onApprove,
  onReject,
}: {
  tool: string
  args: Record<string, unknown>
  provenance: Record<string, string>
  names?: Record<string, string> | undefined
  reason: string
  tainted: boolean
  /** While the decision is on its way: a second press must not decide twice. */
  busy?: boolean
  onApprove: () => void
  onReject: () => void
}) {
  return (
    <Card
      label={`Approve ${tool.replaceAll('_', ' ')}`}
      title={`Approve: ${tool.replaceAll('_', ' ')}`}
      tone={tainted ? 'warning' : 'neutral'}
      actions={
        <>
          <Button onClick={onApprove} disabled={busy}>
            Approve
          </Button>
          <Button variant="secondary" onClick={onReject} disabled={busy}>
            Reject
          </Button>
        </>
      }
    >
      <p className="ps-muted">{asSentence(reason)}</p>
      <dl className="ps-args">
        {Object.entries(args).map(([key, value]) => (
          <div key={key}>
            <dt>
              {argLabel(key)}
              {provenance[key] === 'untrusted' ? (
                <Badge tone="warning">from content you did not write</Badge>
              ) : null}
            </dt>
            <dd>{names?.[key] ?? (typeof value === 'string' ? value : JSON.stringify(value))}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}

const OTHER = 'Something else'

/** ADR 0028: what Sakha asked instead of guessing. Two to four answers to pick from, and
 * always the person's own words as one more; one answer unless `multi`. Native radio buttons
 * and checkboxes in a fieldset, so the keyboard and screen readers work as they do anywhere. */
export function QuestionCard({
  header,
  question,
  options,
  multi,
  tainted,
  busy = false,
  onAnswer,
  onSkip,
}: {
  header: string
  question: string
  options: string[]
  multi: boolean
  tainted: boolean
  busy?: boolean
  onAnswer: (chosen: string[], other: string | null) => void
  onSkip: () => void
}) {
  const [chosen, setChosen] = useState<string[]>([])
  const [writing, setWriting] = useState(false)
  const [other, setOther] = useState('')
  const pick = (option: string, on: boolean) =>
    setChosen((now) =>
      multi ? (on ? [...now, option] : now.filter((o) => o !== option)) : [option],
    )
  const said = writing ? other.trim() : ''
  const ready = !busy && (writing ? said.length > 0 : chosen.length > 0)
  const kind = multi ? 'checkbox' : 'radio'
  return (
    <Card
      label={`Question: ${header}`}
      tone={tainted ? 'warning' : 'accent'}
      actions={
        <>
          <Button disabled={!ready} onClick={() => onAnswer(chosen, said || null)}>
            Answer
          </Button>
          <Button variant="ghost" disabled={busy} onClick={onSkip}>
            Skip
          </Button>
        </>
      }
    >
      <fieldset className="ps-question">
        <legend>
          <Badge tone="accent">{header}</Badge>
          {tainted ? <Badge tone="warning">asked after content you did not write</Badge> : null}
          <span className="ps-question-text">{question}</span>
        </legend>
        {multi ? <p className="ps-muted ps-small">Pick all that fit.</p> : null}
        {options.map((option) => (
          <label key={option} className="ps-option">
            <input
              type={kind}
              name={question}
              checked={chosen.includes(option)}
              onChange={(e) => {
                pick(option, e.target.checked)
                if (!multi) setWriting(false)
              }}
            />
            <span>{option}</span>
          </label>
        ))}
        <label className="ps-option">
          <input
            type={kind}
            name={question}
            checked={writing}
            onChange={(e) => {
              setWriting(e.target.checked)
              if (!multi) setChosen([])
            }}
          />
          <span>{OTHER}</span>
        </label>
        {writing ? (
          <input
            className="ps-input ps-option-other"
            aria-label={`${OTHER}: ${question}`}
            maxLength={500}
            value={other}
            onChange={(e) => setOther(e.target.value)}
            onKeyDown={(e: KeyboardEvent<HTMLInputElement>) => {
              if (sends(e) && ready) onAnswer(chosen, said || null)
            }}
          />
        ) : null}
      </fieldset>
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
  /** The value Sakha holds that this one stands against (A-62): "Keep new" or "Keep old". */
  replaces?: string | null
  onKeepOld?: () => void
  /** Health, money or highly sensitive: "Right" shows the fact in full first (A-61). */
  secondStep?: boolean
}

/** One remembered fact with correct, delete, why, and confirm when it is only a guess. */
export function FactRow(props: FactRowProps) {
  const [editing, setEditing] = useState(false)
  const [checking, setChecking] = useState(false)
  const [draft, setDraft] = useState(props.value)
  const label = factLabel(props.subject, props.predicate)
  const conflict = props.replaces != null
  if (checking && props.onConfirm) {
    const confirm = props.onConfirm
    return (
      <li className="ps-fact">
        <div className="ps-fact-text">
          <span>Keep this as true? </span>
          <strong>
            {label}: {props.value}
          </strong>
        </div>
        <div className="ps-item-actions">
          <Button
            onClick={() => {
              setChecking(false)
              confirm()
            }}
          >
            Keep this
          </Button>
          <Button variant="ghost" onClick={() => setChecking(false)}>
            Cancel
          </Button>
        </div>
      </li>
    )
  }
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
        {conflict ? <span className="ps-muted ps-small"> Instead of: {props.replaces}</span> : null}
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
              <Button
                onClick={props.secondStep ? () => setChecking(true) : props.onConfirm}
                aria-label={`Confirm ${label}`}
              >
                {conflict ? 'Keep new' : 'Right'}
              </Button>
            ) : null}
            {conflict && props.onKeepOld ? (
              <Button
                variant="secondary"
                onClick={props.onKeepOld}
                aria-label={`Keep ${props.replaces}`}
              >
                Keep old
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
            <DeleteButton
              label={label}
              warning="Sakha will no longer know this."
              onDelete={props.onDelete}
            />
          </>
        )}
      </div>
    </li>
  )
}
