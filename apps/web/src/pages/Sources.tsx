import { Button } from '@pa-sakha/ui'
import { type KeyboardEvent, useEffect, useRef, useState } from 'react'
import { api, errorText, must, type Schemas } from '../api'
import { useReturnFocus } from './focus'

type Citation = Schemas['CitationOut']

export const citationText = (c: Citation) => `${c.subject} ${c.predicate} ${c.value}`

/** What Sakha used for a reply (report 40, item 3), as on the phone: each cited fact in words,
 * with correct and forget beside it. Forgetting always takes a second click here, since a
 * citation does not say whether the fact is a sensitive one. */
export function Sources({ citations, onClose }: { citations: Citation[]; onClose: () => void }) {
  const [shown, setShown] = useState(citations)
  const [editing, setEditing] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [forgetting, setForgetting] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const sheet = useRef<HTMLElement>(null)
  useReturnFocus()

  useEffect(() => {
    sheet.current?.querySelector<HTMLElement>('button, input')?.focus()
  }, [])

  const act = async (work: () => Promise<void>) => {
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  const save = (c: Citation) =>
    act(async () => {
      const value = draft.trim()
      const params = { path: { fact_id: c.fact_id } }
      await must(api.PATCH('/v1/memory/facts/{fact_id}', { params, body: { value } }))
      setShown((now) => now.map((x) => (x.fact_id === c.fact_id ? { ...x, value } : x)))
      setEditing(null)
    })

  const forget = (c: Citation) =>
    act(async () => {
      const params = { path: { fact_id: c.fact_id } }
      await must(api.DELETE('/v1/memory/facts/{fact_id}', { params }))
      setShown((now) => now.filter((x) => x.fact_id !== c.fact_id))
      setForgetting(null)
    })

  const keys = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key === 'Escape' && !busy) onClose()
    if (event.key !== 'Tab') return
    const focusable = event.currentTarget.querySelectorAll<HTMLElement>(
      'input, button:not(:disabled)',
    )
    const first = focusable[0]
    const last = focusable[focusable.length - 1]
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last?.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first?.focus()
    }
  }

  return (
    <div className="report-backdrop">
      <section
        ref={sheet}
        role="dialog"
        aria-modal="true"
        aria-labelledby="sources-title"
        className="report-sheet"
        onKeyDown={keys}
      >
        <h2 id="sources-title">What Sakha used</h2>
        {shown.length ? null : <p>Nothing left here: Sakha no longer knows these.</p>}
        <ul className="ps-list">
          {shown.map((c) => (
            <li key={c.fact_id}>
              <p>{citationText(c)}</p>
              {editing === c.fact_id ? (
                <form
                  onSubmit={(event) => {
                    event.preventDefault()
                    void save(c)
                  }}
                >
                  <label>
                    New value for {c.subject} {c.predicate}
                    <input value={draft} onChange={(event) => setDraft(event.target.value)} />
                  </label>
                  <div className="ps-card-actions">
                    <Button type="submit" disabled={busy || !draft.trim()}>
                      Save
                    </Button>
                    <Button variant="secondary" onClick={() => setEditing(null)}>
                      Cancel
                    </Button>
                  </div>
                </form>
              ) : forgetting === c.fact_id ? (
                <div className="ps-card-actions">
                  <span>Sakha will no longer know this.</span>
                  <Button disabled={busy} onClick={() => void forget(c)}>
                    Forget it
                  </Button>
                  <Button variant="secondary" onClick={() => setForgetting(null)}>
                    Keep it
                  </Button>
                </div>
              ) : (
                <div className="ps-card-actions">
                  <Button
                    variant="secondary"
                    aria-label={`Correct ${citationText(c)}`}
                    onClick={() => {
                      setDraft(c.value)
                      setEditing(c.fact_id)
                    }}
                  >
                    Correct
                  </Button>
                  <Button
                    variant="secondary"
                    aria-label={`Forget ${citationText(c)}`}
                    onClick={() => setForgetting(c.fact_id)}
                  >
                    Forget
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
        {error ? (
          <p role="alert" className="app-error">
            {error}
          </p>
        ) : null}
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      </section>
    </div>
  )
}
