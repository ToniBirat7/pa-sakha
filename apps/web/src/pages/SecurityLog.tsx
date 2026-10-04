import { Card } from '@pa-sakha/ui'
import { useEffect, useState } from 'react'
import { api, errorText, must, type Schemas } from '../api'

type Security = Schemas['SecurityOut']

const when = (at: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(at),
  )

/** A-55: when the key that seals a person's content was changed, they can see that it was.
 * Only the operator starts a change; nothing here does. */
export function SecurityLog() {
  const [state, setState] = useState<Security | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let current = true
    must(api.GET('/v1/me/security'))
      .then((loaded) => current && setState(loaded))
      .catch((e: unknown) => current && setError(errorText(e)))
    return () => {
      current = false
    }
  }, [])

  return (
    <Card title="Security log" label="Security log">
      {state?.rotations.length ? (
        <ul className="ps-list">
          {state.rotations.map((r) => (
            <li key={r.at} className="ps-item">
              <span>
                {r.finished
                  ? 'Your content was sealed again under a new key.'
                  : 'Your content is being sealed again under a new key.'}
              </span>
              <span className="ps-muted ps-small">{when(r.at)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="ps-muted">
          What you tell Sakha is sealed with a key of your own. If that key is ever changed, it is
          listed here. It has not been.
        </p>
      )}
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
    </Card>
  )
}
