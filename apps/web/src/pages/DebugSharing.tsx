import {
  keptTurns,
  readLine,
  reportLine,
  reportReadLine,
  sharingIntro,
  trustWhen,
} from '@pa-sakha/ts-core'
import { Button, Card } from '@pa-sakha/ui'
import { useEffect, useState } from 'react'
import { api, errorText, must, type Schemas } from '../api'

type Sharing = Schemas['SharingOut']

/** #70: the user decides whether the team may see their turns to fix a bad answer, and sees
 * every time someone did. */
export function DebugSharing() {
  const [state, setState] = useState<Sharing | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let current = true
    must(api.GET('/v1/me/debug'))
      .then((loaded) => current && setState(loaded))
      .catch((e: unknown) => current && setError(errorText(e)))
    return () => {
      current = false
    }
  }, [])

  const change = async (share: boolean) => {
    setError('')
    try {
      setState(
        await must(
          share ? api.POST('/v1/me/debug', { body: { days: 7 } }) : api.DELETE('/v1/me/debug'),
        ),
      )
    } catch (e) {
      setError(errorText(e))
    }
  }

  const withdraw = async (messageId: string) => {
    setError('')
    try {
      await must(
        api.DELETE('/v1/chat/{message_id}/report', { params: { path: { message_id: messageId } } }),
      )
      setState(await must(api.GET('/v1/me/debug')))
    } catch (e) {
      setError(errorText(e))
    }
  }

  const sharing = state?.sharing_until
  return (
    <Card
      title="Help fix a problem"
      label="Help fix a problem"
      actions={
        state === null ? null : sharing ? (
          <Button variant="secondary" onClick={() => void change(false)}>
            Stop sharing and delete
          </Button>
        ) : (
          <Button variant="secondary" onClick={() => void change(true)}>
            Share for 7 days
          </Button>
        )
      }
    >
      {sharing ? (
        <p role="status">
          Sharing until {trustWhen(sharing)}. {keptTurns(state?.captures ?? 0)}
        </p>
      ) : (
        <p className="ps-muted">{sharingIntro}</p>
      )}
      {state?.reads.length ? (
        <ul className="ps-list">
          {state.reads.map((r) => (
            <li key={r.at} className="ps-item">
              <span>{readLine(r)}</span>
              <span className="ps-muted ps-small">{trustWhen(r.at)}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {state?.reports.length ? (
        <section aria-label="Your reports">
          <h3>Your reports</h3>
          <ul className="ps-list">
            {state.reports.map((report) => (
              <li key={report.id} className="ps-item">
                <span>{reportLine(report)}</span>
                <Button
                  variant="secondary"
                  onClick={() => void withdraw(report.message_id)}
                  aria-label={`Withdraw ${reportLine(report)}`}
                >
                  Withdraw
                </Button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {state?.report_reads.length ? (
        <section aria-label="Report reads">
          <h3>Report reads</h3>
          <ul className="ps-list">
            {state.report_reads.map((read) => (
              <li key={`${read.report_id}-${read.at}`} className="ps-item">
                {reportReadLine(read)}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
    </Card>
  )
}
