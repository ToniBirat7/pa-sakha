import { Badge, Button, Card } from '@pa-sakha/ui'
import { useEffect, useState } from 'react'
import { api, errorText, must, type Schemas } from '../api'

type Connector = Schemas['ConnectorOut']

const OUTCOME: Record<string, string> = {
  connected: 'Google Calendar is connected. Your events will show on Today in a moment.',
  declined: 'Google Calendar was not connected.',
  failed: 'Google Calendar could not be connected. Try again.',
}

const when = (at: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(at),
  )

/** #33: read-only Google Calendar, connected through Google's own consent page. */
export function Connections() {
  const [calendar, setCalendar] = useState<Connector | null>(null)
  const [error, setError] = useState('')
  const outcome = new URLSearchParams(window.location.search).get('calendar') ?? ''

  useEffect(() => {
    // Right after connecting, the first sync runs in the background: check back until it
    // lands, so "Last updated" appears without a reload.
    let current = true
    let tries = 0
    let timer: ReturnType<typeof setTimeout> | undefined
    const load = () =>
      must(api.GET('/v1/connectors'))
        .then((list) => {
          if (!current) return
          const found = list[0] ?? null
          setCalendar(found)
          const syncing =
            outcome === 'connected' && found?.status === 'connected' && !found.synced_at
          if (syncing && tries++ < 40) timer = setTimeout(() => void load(), 1500)
        })
        .catch((e: unknown) => current && setError(errorText(e)))
    void load()
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [outcome])

  const disconnect = async () => {
    try {
      await must(api.DELETE('/v1/connectors/google'))
      setCalendar(calendar && { ...calendar, status: 'not_connected', synced_at: null })
    } catch (e) {
      setError(errorText(e))
    }
  }

  const connect = (
    <a
      className="ps-button ps-button-secondary app-link-button"
      href="/v1/connectors/google/connect?next=/settings"
    >
      {calendar?.status === 'broken' ? 'Reconnect Google Calendar' : 'Connect Google Calendar'}
    </a>
  )
  return (
    <Card
      title="Connections"
      label="Connections"
      actions={
        calendar === null ? null : calendar.status === 'connected' ? (
          <Button variant="secondary" onClick={() => void disconnect()}>
            Disconnect Google Calendar
          </Button>
        ) : (
          connect
        )
      }
    >
      {OUTCOME[outcome] ? <p role="status">{OUTCOME[outcome]}</p> : null}
      <p>
        Google Calendar{' '}
        {calendar?.status === 'connected' ? <Badge tone="success">connected</Badge> : null}
        {calendar?.status === 'broken' ? <Badge tone="warning">needs reconnecting</Badge> : null}
      </p>
      <p className="ps-muted ps-small">
        {calendar?.synced_at
          ? `Last updated ${when(calendar.synced_at)}.`
          : 'Sakha reads your events to plan around them. It never changes your calendar.'}
      </p>
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
    </Card>
  )
}
