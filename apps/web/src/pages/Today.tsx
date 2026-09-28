import { Badge, Button, CapturePill, Card, ItemRow, RitualCard } from '@pa-sakha/ui'
import { useCallback, useEffect, useState } from 'react'
import { api, errorText, must, type Schemas, zone } from '../api'

type Item = Schemas['ItemOut']
type Ritual = Schemas['RitualOut']
type Dump = Schemas['DumpOut']
type CalendarEvent = Schemas['CalendarEventOut']

const clock = (at: string) =>
  new Intl.DateTimeFormat(undefined, { timeStyle: 'short' }).format(new Date(at))
const span = (e: CalendarEvent) => (e.all_day ? 'All day' : `${clock(e.start)} - ${clock(e.end)}`)

const KIND = { task: 'Task', commitment: 'Promise', note: 'Note' } as Record<string, string>

export function when(item: Item): string | undefined {
  if (!item.due_at) return undefined
  const options: Intl.DateTimeFormatOptions = item.all_day
    ? { dateStyle: 'medium' }
    : { dateStyle: 'medium', timeStyle: 'short' }
  return new Intl.DateTimeFormat(undefined, options).format(new Date(item.due_at))
}

function meta(item: Item): string {
  const person = item.person
    ? item.direction === 'they_owe'
      ? `${item.person} owes you`
      : item.person
    : undefined
  return [KIND[item.kind] ?? item.kind, person, when(item)].filter(Boolean).join(' · ')
}

function tomorrowMorning(): string {
  const at = new Date()
  at.setDate(at.getDate() + 1)
  at.setHours(9, 0, 0, 0)
  return at.toISOString()
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

export function Today() {
  const [rituals, setRituals] = useState<Ritual[]>([])
  const [events, setEvents] = useState<CalendarEvent[]>([])
  const [items, setItems] = useState<Item[]>([])
  const [loaded, setLoaded] = useState(false)
  const [dump, setDump] = useState<Dump | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [undone, setUndone] = useState('')

  const load = useCallback(async () => {
    try {
      const [today, open, calendar] = await Promise.all([
        must(api.GET('/v1/rituals/today')),
        must(api.GET('/v1/items')),
        must(api.GET('/v1/calendar/today')),
      ])
      setRituals(today)
      setItems(open)
      setEvents(calendar)
      setLoaded(true)
    } catch (e) {
      setError(errorText(e))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const capture = async (text: string) => {
    setBusy(true)
    setError('')
    setUndone('')
    try {
      let result = await must(api.POST('/v1/dumps', { body: { text, timezone: zone } }))
      setDump(result)
      const deadline = Date.now() + 60_000
      while (result.status === 'queued' && Date.now() < deadline) {
        await pause(600)
        const params = { path: { event_id: result.id } }
        result = await must(api.GET('/v1/dumps/{event_id}', { params }))
      }
      setDump(result)
      await load()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const act = async (item: Item, action: 'done' | 'drop' | 'snooze') => {
    const params = { path: { item_id: item.id } }
    try {
      if (action === 'snooze') {
        const body = { until: tomorrowMorning() }
        await must(api.POST('/v1/items/{item_id}/snooze', { params, body }))
      } else if (action === 'done') {
        await must(api.POST('/v1/items/{item_id}/done', { params }))
      } else {
        await must(api.POST('/v1/items/{item_id}/drop', { params }))
      }
      await load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  const forgetDump = async (id: string) => {
    try {
      const gone = await must(
        api.DELETE('/v1/dumps/{event_id}', { params: { path: { event_id: id } } }),
      )
      setDump(null)
      setUndone(
        `Deleted what you said, with ${plural(gone.items, 'item', 'items')} and ${plural(gone.facts, 'memory', 'memories')} from it.`,
      )
      await load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  const accept = async (id: string) => {
    try {
      await must(
        api.POST('/v1/rituals/{ritual_id}/accept', { params: { path: { ritual_id: id } } }),
      )
      await load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  return (
    <>
      <h1 className="app-title">Today</h1>
      <section className="app-section">
        <CapturePill onSubmit={capture} busy={busy} />
      </section>
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
      {undone ? <p role="status">{undone}</p> : null}
      {dump ? (
        <Card
          label="Last capture"
          tone={dump.status === 'paused' ? 'danger' : 'neutral'}
          title={dump.status === 'queued' ? 'Sorting' : undefined}
          actions={
            dump.status === 'queued' ? null : (
              <Button variant="secondary" onClick={() => void forgetDump(dump.id)}>
                Delete what I said
              </Button>
            )
          }
        >
          <p>{dump.message}</p>
          {dump.items?.length ? (
            <ul className="app-sorted">
              {dump.items.map((item) => (
                <li key={item.id}>
                  <Badge tone="accent">{KIND[item.kind] ?? item.kind}</Badge> {item.title}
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
                <span className="ps-muted ps-small">{span(e)}</span>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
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
      <Card title="Open" label="Open items">
        {items.length ? (
          <ul className="ps-list">
            {items.map((item) => (
              <ItemRow
                key={item.id}
                title={item.title}
                meta={meta(item)}
                onDone={() => void act(item, 'done')}
                {...(item.kind === 'note' ? {} : { onSnooze: () => void act(item, 'snooze') })}
                onDrop={() => void act(item, 'drop')}
              />
            ))}
          </ul>
        ) : (
          <p className="ps-muted">
            {loaded ? "Nothing open. Say what's on your mind above." : 'Loading'}
          </p>
        )}
      </Card>
    </>
  )
}
