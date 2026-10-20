import { rotationLine, securityEmpty, trustWhen } from '@pa-sakha/ts-core'
import { Card } from '@pa-sakha/ui'
import { useEffect, useState } from 'react'
import { api, errorText, must, type Schemas } from '../api'

type Security = Schemas['SecurityOut']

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
              <span>{rotationLine(r)}</span>
              <span className="ps-muted ps-small">{trustWhen(r.at)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="ps-muted">{securityEmpty}</p>
      )}
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
    </Card>
  )
}
