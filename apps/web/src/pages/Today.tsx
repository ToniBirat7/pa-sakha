import {
  backLine,
  DOCUMENT_TYPES,
  deletedSummary,
  documentMeta,
  eventSpan,
  type InboxEntry,
  inboxEntries,
  itemMeta,
  keepLink,
  keptNote,
  kindLabel,
  linkName,
  tomorrowMorning,
  UNSORTED,
  UNSORTED_NOTE,
  uploadDocument,
  waitingLines,
} from '@pa-sakha/ts-core'
import { Badge, Button, CapturePill, Card, DeleteButton, ItemRow, RitualCard } from '@pa-sakha/ui'
import { useCallback, useEffect, useRef, useState } from 'react'
import { api, clientId, errorText, must, type Schemas, sendOnce, zone } from '../api'
import { Link } from '../router'
import { VOICE_UPDATED } from '../voice/VoiceHome'

type Item = Schemas['ItemOut']
type Ritual = Schemas['RitualOut']
type Dump = Schemas['DumpOut']
type CalendarEvent = Schemas['CalendarEventOut']
type Doc = Schemas['DocumentOut']
type Inbox = Schemas['InboxOut']

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/** The day as the person reads it: "Sunday, 1 November". */
const DAY = new Intl.DateTimeFormat(undefined, { weekday: 'long', day: 'numeric', month: 'long' })

export function Today() {
  const [rituals, setRituals] = useState<Ritual[]>([])
  const [events, setEvents] = useState<CalendarEvent[]>([])
  const [items, setItems] = useState<Item[]>([])
  const [loaded, setLoaded] = useState(false)
  const [dump, setDump] = useState<Dump | null>(null)
  const [slow, setSlow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [sending, setSending] = useState(false) // a link or a file is on its way
  const changing = useRef(new Set<string>())
  const unsent = useRef<{ text: string; id: string } | null>(null) // a capture that failed
  const [error, setError] = useState('')
  const [unloaded, setUnloaded] = useState('') // what a load could not get
  const [undone, setUndone] = useState('')
  const [docs, setDocs] = useState<Doc[]>([])
  const [mine, setMine] = useState(false)
  const [filed, setFiled] = useState('')
  const [link, setLink] = useState('')
  const [inbox, setInbox] = useState<Inbox | null>(null)
  const [putOff, setPutOff] = useState('')

  // Each part by itself: a calendar or a file list that fails must not keep the open items
  // from showing. What failed is said once, with a way to ask again, and a later load that
  // works takes the message away.
  const load = useCallback(async () => {
    const [today, open, calendar, files, waiting] = await Promise.allSettled([
      must(api.GET('/v1/rituals/today')),
      must(api.GET('/v1/items')),
      must(api.GET('/v1/calendar/today')),
      must(api.GET('/v1/documents')),
      must(api.GET('/v1/inbox')),
    ])
    if (today.status === 'fulfilled') setRituals(today.value)
    if (open.status === 'fulfilled') setItems(open.value)
    if (calendar.status === 'fulfilled') setEvents(calendar.value)
    if (files.status === 'fulfilled') setDocs(files.value)
    if (waiting.status === 'fulfilled') setInbox(waiting.value)
    if (open.status === 'fulfilled') setLoaded(true)
    const failed = [today, open, calendar, files, waiting].find(
      (part) => part.status === 'rejected',
    )
    setUnloaded(failed?.status === 'rejected' ? errorText(failed.reason) : '')
  }, [])

  useEffect(() => {
    void load()
    const refreshFromVoice = () => void load()
    window.addEventListener(VOICE_UPDATED, refreshFromVoice)
    return () => window.removeEventListener(VOICE_UPDATED, refreshFromVoice)
  }, [load])

  /** Shows a capture and waits while it is sorted, up to a minute. However the watch ends,
   * by the minute passing or by a request failing, a capture still unsorted stops saying
   * "Sorting": nobody is looking any more. */
  const follow = async (first: Dump) => {
    let result = first
    setDump(result)
    setSlow(false)
    const deadline = Date.now() + 60_000
    try {
      while (result.status === 'queued' && Date.now() < deadline) {
        await pause(600)
        const params = { path: { event_id: result.id } }
        result = await must(api.GET('/v1/dumps/{event_id}', { params }))
      }
    } finally {
      setDump(result)
      setSlow(result.status === 'queued')
    }
  }

  const capture = async (text: string) => {
    setBusy(true)
    setError('')
    setUndone('')
    // Words sent again after a failure go under the id they had: the first send may have
    // arrived, and a new id would store the capture twice.
    const id = unsent.current?.text === text ? unsent.current.id : clientId()
    try {
      // A dropped connection sends the same id again, so it is still one capture.
      const kept = await sendOnce(
        (id) => must(api.POST('/v1/dumps', { body: { text, timezone: zone, id } })),
        800,
        id,
      )
      unsent.current = null
      // From here it is stored. A failure while watching it be sorted is not a failed
      // capture: the box must not keep the words, or sending them again makes a second one.
      try {
        await follow(kept)
        await load()
      } catch (e) {
        setError(errorText(e))
      }
    } catch (e) {
      setError(errorText(e))
      unsent.current = { text, id }
      throw e // the capture box keeps the words when its handler fails
    } finally {
      setBusy(false)
    }
  }

  /** One change to one thing at a time: a second click while the first is on its way does
   * nothing, where it kept a page twice or asked for the same task to be done twice (report
   * 29, C5). `what` names the thing, so another task can still be ticked off meanwhile. What
   * went wrong is said. */
  const once = async (what: string, work: () => Promise<void>) => {
    if (changing.current.has(what)) return
    changing.current.add(what)
    try {
      await work()
    } catch (e) {
      setError(errorText(e))
    } finally {
      changing.current.delete(what)
    }
  }

  /** A link or a file being kept: one at a time, with their buttons disabled meanwhile. */
  const send = (work: () => Promise<void>) =>
    once('send', async () => {
      setSending(true)
      try {
        await work()
      } finally {
        setSending(false)
      }
    })

  const upload = async (file: File) => {
    let sorting = ''
    await send(async () => {
      setError('')
      setFiled('')
      const stored = await must(uploadDocument(api, file, file.name, mine, zone))
      setFiled(keptNote(file.name, stored))
      sorting = stored.event_id ?? ''
      await load()
    })
    if (!sorting) return
    try {
      // Watched outside `once`: it can take a minute, and the page is not held for that.
      const params = { path: { event_id: sorting } }
      await follow(await must(api.GET('/v1/dumps/{event_id}', { params })))
      await load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  const removeDoc = (doc: Doc) =>
    once(`file ${doc.id}`, async () => {
      await must(
        api.DELETE('/v1/documents/{document_id}', { params: { path: { document_id: doc.id } } }),
      )
      setFiled(`Deleted ${doc.name}.`)
      await load()
    })

  const act = (item: Item, action: 'done' | 'drop' | 'snooze') =>
    once(`item ${item.id}`, async () => {
      const params = { path: { item_id: item.id } }
      if (action === 'snooze') {
        const body = { until: tomorrowMorning() }
        await must(api.POST('/v1/items/{item_id}/snooze', { params, body }))
      } else if (action === 'done') {
        await must(api.POST('/v1/items/{item_id}/done', { params }))
      } else {
        await must(api.POST('/v1/items/{item_id}/drop', { params }))
      }
      await load()
    })

  const forgetDump = (id: string) =>
    once(`capture ${id}`, async () => {
      const gone = await must(
        api.DELETE('/v1/dumps/{event_id}', { params: { path: { event_id: id } } }),
      )
      setDump(null)
      setUndone(deletedSummary(gone))
      await load()
    })

  const accept = (id: string) =>
    once(`plan ${id}`, async () => {
      await must(
        api.POST('/v1/rituals/{ritual_id}/accept', { params: { path: { ritual_id: id } } }),
      )
      await load()
    })

  const keep = () =>
    send(async () => {
      setError('')
      setFiled('')
      const url = link.trim()
      const stored = await must(keepLink(api, url))
      setLink('')
      setFiled(keptNote(`the page from ${linkName(url)}`, stored))
      await load()
    })

  // "Not now" (A-60): the card leaves this list until the next ritual, the second time
  // until the weekly review.
  const later = (entry: InboxEntry) =>
    once(`later ${entry.id}`, async () => {
      const { until } = await must(
        api.POST('/v1/inbox/later', { body: { kind: entry.kind, id: entry.id } }),
      )
      setPutOff(backLine(until))
      await load()
    })

  const waits = inbox ? waitingLines(inbox) : { chat: '', memory: '' }

  return (
    <>
      <header className="app-today-head">
        <h1 className="app-title">Today</h1>
        <p className="app-today-date">{DAY.format(new Date())}</p>
      </header>
      {rituals.map((r) => (
        <RitualCard
          key={r.id}
          kind={r.kind}
          text={r.text}
          priorities={r.priorities}
          accepted={r.status === 'accepted'}
          onAccept={() => void accept(r.id)}
        />
      ))}
      {waits.chat || waits.memory ? (
        <Card title="Needs you" tone="accent" label="Needs you">
          {waits.chat ? (
            <p>
              {waits.chat}{' '}
              <Link className="app-link" to="/">
                Answer in Chat
              </Link>
            </p>
          ) : null}
          {waits.memory ? (
            <p>
              {waits.memory}{' '}
              <Link className="app-link" to="/knowledge">
                Check in Knowledge
              </Link>
            </p>
          ) : null}
          <ul className="ps-list">
            {inbox
              ? inboxEntries(inbox).map((entry) => (
                  <li key={entry.id} className="app-waiting">
                    <span>
                      {entry.text}
                      <span className="ps-muted ps-small app-outcome">{entry.outcome}</span>
                    </span>
                    <Button
                      variant="ghost"
                      aria-label={`Not now: ${entry.text}`}
                      onClick={() => void later(entry)}
                    >
                      Not now
                    </Button>
                  </li>
                ))
              : null}
          </ul>
        </Card>
      ) : null}
      {putOff ? <p role="status">{putOff}</p> : null}
      <section className="app-section">
        <CapturePill onSubmit={capture} busy={busy} />
        <div className="app-capture-extras">
          <label className="ps-button ps-button-secondary">
            Add a file
            <input
              type="file"
              accept={DOCUMENT_TYPES}
              className="app-visually-hidden"
              disabled={sending}
              onChange={(e) => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (file) void upload(file)
              }}
            />
          </label>
          <label className="ps-small app-mine">
            <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> I
            wrote this
          </label>
          <form
            className="app-link-form"
            onSubmit={(e) => {
              e.preventDefault()
              void keep()
            }}
          >
            <label className="app-visually-hidden" htmlFor="today-link">
              A link to keep
            </label>
            <input
              id="today-link"
              className="ps-input"
              type="url"
              inputMode="url"
              name="link"
              autoComplete="off"
              spellCheck={false}
              placeholder="Or paste a link to a page…"
              value={link}
              onChange={(e) => setLink(e.target.value)}
            />
            <Button type="submit" variant="secondary" disabled={!link.trim() || sending}>
              Keep the page
            </Button>
          </form>
        </div>
        {filed ? <p role="status">{filed}</p> : null}
      </section>
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
      {unloaded && !error ? (
        <p role="alert" className="app-error">
          {unloaded} <Button onClick={() => void load()}>Load again</Button>
        </p>
      ) : null}
      {undone ? <p role="status">{undone}</p> : null}
      {dump ? (
        <Card
          label="Last capture"
          tone={dump.status === 'paused' ? 'danger' : 'neutral'}
          title={dump.status !== 'queued' ? undefined : slow ? UNSORTED : 'Sorting…'}
          actions={
            dump.status === 'queued' ? null : (
              <DeleteButton
                variant="secondary"
                label="what I said"
                warning="What Sakha took from it goes too."
                onDelete={() => void forgetDump(dump.id)}
              >
                Delete what I said
              </DeleteButton>
            )
          }
        >
          <p>{dump.message}</p>
          {slow ? <p className="ps-muted">{UNSORTED_NOTE}</p> : null}
          {dump.items?.length ? (
            <ul className="app-sorted">
              {dump.items.map((item) => (
                <li key={item.id}>
                  <Badge tone="accent">{kindLabel(item.kind)}</Badge> {item.title}
                </li>
              ))}
            </ul>
          ) : null}
        </Card>
      ) : null}
      {events.length ? (
        <Card title="Calendar" label="Calendar">
          <ul className="ps-list">
            {events.map((e) => (
              <li key={`${e.start}-${e.title}`} className="ps-item">
                <span className="ps-item-text">
                  {e.title}
                  {e.location ? <span className="ps-muted"> ({e.location})</span> : null}
                </span>
                <span className="ps-muted ps-small">{eventSpan(e)}</span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
      {docs.length ? (
        <Card title="Files" label="Files">
          <ul className="ps-list">
            {docs.map((d) => (
              <li key={d.id} className="ps-item">
                <div className="ps-item-text">
                  <div>
                    <a className="app-link" href={`/v1/documents/${d.id}/file`}>
                      {d.name}
                    </a>
                  </div>
                  <div className="ps-muted ps-small">{documentMeta(d)}</div>
                </div>
                <DeleteButton
                  variant="ghost"
                  label={d.name}
                  warning="The file and what Sakha read in it go."
                  onDelete={() => void removeDoc(d)}
                />
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
      <Card title="Open" label="Open items">
        {items.length ? (
          <ul className="ps-list">
            {items.map((item) => (
              <ItemRow
                key={item.id}
                title={item.title}
                meta={itemMeta(item)}
                onDone={() => void act(item, 'done')}
                {...(item.kind === 'note' ? {} : { onSnooze: () => void act(item, 'snooze') })}
                onDrop={() => void act(item, 'drop')}
              />
            ))}
          </ul>
        ) : (
          <p className="ps-muted">
            {loaded
              ? "Nothing open. Say what's on your mind above."
              : unloaded
                ? 'Not loaded.'
                : 'Loading…'}
          </p>
        )}
      </Card>
    </>
  )
}
