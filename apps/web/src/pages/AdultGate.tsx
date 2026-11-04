import { Button, Card } from '@pa-sakha/ui'
import { useState } from 'react'
import { api, errorText, must } from '../api'

export function AdultGate({ onDone }: { onDone: () => Promise<void> }) {
  const [adult, setAdult] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const confirm = async () => {
    setBusy(true)
    setError('')
    try {
      await must(api.POST('/v1/me/adult-confirmation'))
      await onDone()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <h1 className="app-visually-hidden">Confirm your age</h1>
      <Card
        title="Before we start"
        label="Confirm your age"
        actions={
          <Button onClick={() => void confirm()} disabled={!adult || busy} aria-busy={busy}>
            {busy ? 'Continuing…' : 'Continue'}
          </Button>
        }
      >
        <p>Sakha is for adults only.</p>
        <label className="app-check">
          <input type="checkbox" checked={adult} onChange={(e) => setAdult(e.target.checked)} />
          <span>I am 18 or older</span>
        </label>
        {error ? <p role="alert">{error}</p> : null}
      </Card>
    </>
  )
}
