import { NOTICE_VERSION, READERS, READERS_TITLE } from '@pa-sakha/ts-core'
import { Button, Card } from '@pa-sakha/ui'
import { useState } from 'react'
import { api, errorText, must } from '../api'
import { LegalLinks } from './LegalLinks'

/** 18+ and the notice of who reads what, accepted together before anything is collected
 * (ADR 0011, ADR 0039). */
export function AdultGate({ onDone }: { onDone: () => Promise<void> }) {
  const [adult, setAdult] = useState(false)
  const [notice, setNotice] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const confirm = async () => {
    setBusy(true)
    setError('')
    try {
      await must(
        api.POST('/v1/me/adult-confirmation', { body: { notice_version: NOTICE_VERSION } }),
      )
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
      <Card title={READERS_TITLE} label={READERS_TITLE}>
        {READERS.map((line) => (
          <p key={line}>{line}</p>
        ))}
        <LegalLinks />
      </Card>
      <Card
        title="Before we start"
        label="Confirm your age and the notice"
        actions={
          <Button
            onClick={() => void confirm()}
            disabled={!adult || !notice || busy}
            aria-busy={busy}
          >
            {busy ? 'Continuing…' : 'Continue'}
          </Button>
        }
      >
        <p>Sakha is for adults only.</p>
        <label className="app-check">
          <input type="checkbox" checked={adult} onChange={(e) => setAdult(e.target.checked)} />
          <span>I am 18 or older</span>
        </label>
        <label className="app-check">
          <input type="checkbox" checked={notice} onChange={(e) => setNotice(e.target.checked)} />
          <span>I have read who reads what I tell Sakha, and I agree</span>
        </label>
        {error ? <p role="alert">{error}</p> : null}
      </Card>
    </>
  )
}
