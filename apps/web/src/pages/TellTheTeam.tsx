import { TEAM_NOTE_MAX, teamIntro, teamNotWatched, teamRefused, teamSent } from '@pa-sakha/ts-core'
import { Button, Card } from '@pa-sakha/ui'
import { useState } from 'react'
import { api } from '../api'

/** ADR 0039: a note for the people who make Sakha, sealed with the person's key and read by
 * hand; Sakha never sees it. */
export function TellTheTeam() {
  const [words, setWords] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState('')
  const [error, setError] = useState('')

  const send = async () => {
    if (busy || !words.trim()) return
    setBusy(true)
    setDone('')
    setError('')
    try {
      const { response } = await api.POST('/v1/me/feedback', { body: { text: words } })
      if (response.ok) {
        setWords('')
        setDone(teamSent)
      } else {
        setError(teamRefused(response.status))
      }
    } catch {
      setError(teamRefused(0))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card
      title="Tell the team"
      label="Tell the team"
      actions={
        <Button variant="secondary" disabled={busy || !words.trim()} onClick={() => void send()}>
          Send to the team
        </Button>
      }
    >
      <p className="ps-muted">{teamIntro}</p>
      <label className="app-field">
        <span className="app-label">Your note</span>
        <textarea
          id="team-note"
          className="ps-input"
          maxLength={TEAM_NOTE_MAX}
          rows={4}
          value={words}
          onChange={(e) => {
            setWords(e.target.value)
            setDone('')
          }}
        />
      </label>
      <p className="ps-muted ps-small">{teamNotWatched}</p>
      {done ? <p role="status">{done}</p> : null}
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
    </Card>
  )
}
