import { Button, Card } from '@pa-sakha/ui'
import { useEffect, useState } from 'react'
import { api, errorText, must, type Schemas } from '../api'

type Sharing = Schemas['SharingOut']

const when = (at: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(at),
  )

const kept = (n: number) =>
  n === 1 ? '1 conversation turn kept.' : `${n} conversation turns kept.`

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
          Sharing until {when(sharing)}. {kept(state?.captures ?? 0)}
        </p>
      ) : (
        <p className="ps-muted">
          If Sakha gets something wrong, you can let the team see your conversations for 7 days to
          fix it. They stay sealed with your key, every look at them is listed here, and stopping
          deletes them at once.
        </p>
      )}
      {state?.reads.length ? (
        <ul className="ps-list">
          {state.reads.map((r) => (
            <li key={r.at} className="ps-item">
              <span>
                Read by {r.operator}: {r.reason}
              </span>
              <span className="ps-muted ps-small">{when(r.at)}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
    </Card>
  )
}
