import { READERS, READERS_TITLE } from '@pa-sakha/ts-core'
import { Button, Card, type PaletteName, paletteLabels } from '@pa-sakha/ui'
import { type FormEvent, useEffect, useState } from 'react'
import { api, errorText, must, type Schemas } from '../api'
import { applyPalette, applyTheme, savedPalette, savedTheme, type ThemeChoice } from '../theme'
import { Connections } from './Connections'
import { DebugSharing } from './DebugSharing'
import { LegalLinks } from './LegalLinks'
import { SecurityLog } from './SecurityLog'
import { TellTheTeam } from './TellTheTeam'

type Prefs = Schemas['SettingsIn']

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const hhmm = (value: string | undefined) => (value ?? '').slice(0, 5)

// The browser's own list of time zone names, offered as the field is typed in.
const ZONES: string[] = Intl.supportedValuesOf?.('timeZone') ?? []

function TimeField({
  label,
  value,
  onChange,
}: {
  label: string
  value: string | undefined
  onChange: (value: string) => void
}) {
  return (
    <label className="app-field">
      <span className="app-label">{label}</span>
      <input
        className="ps-input"
        type="time"
        value={hhmm(value)}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  )
}

export function Settings({ onLeave }: { onLeave: (message: string) => void }) {
  const [prefs, setPrefs] = useState<Prefs | null>(null)
  const [theme, setTheme] = useState<ThemeChoice>(savedTheme)
  const [palette, setPalette] = useState<PaletteName>(savedPalette)
  const [confirmDelete, setConfirmDelete] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    // A late answer must not overwrite what the user has started editing.
    let current = true
    must(api.GET('/v1/me/settings'))
      .then((loaded) => current && setPrefs(loaded))
      .catch((e: unknown) => current && setError(errorText(e)))
    return () => {
      current = false
    }
  }, [])

  const set = (change: Partial<Prefs>) => prefs && setPrefs({ ...prefs, ...change })

  const [saving, setSaving] = useState(false)
  const save = async (event: FormEvent) => {
    event.preventDefault()
    if (!prefs || saving) return
    setError('')
    setNotice('')
    setSaving(true)
    try {
      setPrefs(await must(api.PUT('/v1/me/settings', { body: prefs })))
      setNotice('Saved.')
    } catch (e) {
      setError(errorText(e))
    } finally {
      setSaving(false)
    }
  }

  const signOut = async () => {
    try {
      await must(api.POST('/v1/auth/logout'))
      onLeave('You are signed out.')
    } catch (e) {
      setError(errorText(e))
    }
  }

  const deleteAccount = async () => {
    try {
      await must(api.DELETE('/v1/me'))
      onLeave('Your account and everything Sakha knew about you are deleted.')
    } catch (e) {
      setError(errorText(e))
    }
  }

  const chooseTheme = (choice: ThemeChoice) => {
    setTheme(choice)
    applyTheme(choice)
  }

  const choosePalette = (name: PaletteName) => {
    setPalette(name)
    applyPalette(name)
  }

  return (
    <>
      <h1 className="app-title">Settings</h1>
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
      {notice ? <p role="status">{notice}</p> : null}
      {prefs ? (
        <form onSubmit={(e) => void save(e)} aria-label="Rituals">
          <Card
            title="Rituals"
            label="Rituals"
            actions={
              <Button type="submit" disabled={saving} aria-busy={saving}>
                {saving ? 'Saving…' : 'Save'}
              </Button>
            }
          >
            <label className="app-check">
              <input
                type="checkbox"
                checked={prefs.rituals_on ?? true}
                onChange={(e) => set({ rituals_on: e.target.checked })}
              />
              <span>Morning plan, evening check-in and weekly review</span>
            </label>
            <div className="app-grid">
              <TimeField
                label="Morning plan"
                value={prefs.morning_at}
                onChange={(v) => set({ morning_at: v })}
              />
              <TimeField
                label="Evening check-in"
                value={prefs.evening_at}
                onChange={(v) => set({ evening_at: v })}
              />
              <label className="app-field">
                <span className="app-label">Weekly review</span>
                <select
                  className="ps-input"
                  value={prefs.weekly_day ?? 6}
                  onChange={(e) => set({ weekly_day: Number(e.target.value) })}
                >
                  {DAYS.map((d, i) => (
                    <option key={d} value={i}>
                      {d}
                    </option>
                  ))}
                </select>
              </label>
              <TimeField
                label="Quiet from"
                value={prefs.quiet_start}
                onChange={(v) => set({ quiet_start: v })}
              />
              <TimeField
                label="Quiet until"
                value={prefs.quiet_end}
                onChange={(v) => set({ quiet_end: v })}
              />
              <label className="app-field">
                <span className="app-label">Nudges a day</span>
                <input
                  className="ps-input"
                  type="number"
                  min={0}
                  max={10}
                  value={prefs.nudge_budget ?? 3}
                  onChange={(e) => set({ nudge_budget: Number(e.target.value) })}
                />
              </label>
              <label className="app-field">
                <span className="app-label">Time zone</span>
                <input
                  className="ps-input"
                  name="timezone"
                  list="time-zones"
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="Asia/Kathmandu…"
                  value={prefs.timezone}
                  onChange={(e) => set({ timezone: e.target.value })}
                />
                <datalist id="time-zones">
                  {ZONES.map((zone) => (
                    <option key={zone} value={zone} />
                  ))}
                </datalist>
              </label>
            </div>
          </Card>
        </form>
      ) : null}
      <Card title="Appearance" label="Appearance">
        <fieldset className="app-choices app-segments">
          <legend className="app-visually-hidden">Theme</legend>
          {(['system', 'light', 'dark'] as const).map((choice) => (
            <label key={choice} className="app-check">
              <input
                type="radio"
                name="theme"
                checked={theme === choice}
                onChange={() => chooseTheme(choice)}
              />
              <span>
                {choice === 'system'
                  ? 'Match my device'
                  : `${choice[0]?.toUpperCase()}${choice.slice(1)}`}
              </span>
            </label>
          ))}
        </fieldset>
        <fieldset className="app-choices app-segments">
          <legend className="app-visually-hidden">Palette</legend>
          {(Object.keys(paletteLabels) as PaletteName[]).map((name) => (
            <label key={name} className="app-check">
              <input
                type="radio"
                name="palette"
                checked={palette === name}
                onChange={() => choosePalette(name)}
              />
              <span>{paletteLabels[name]}</span>
            </label>
          ))}
        </fieldset>
      </Card>
      <Card title={READERS_TITLE} label={READERS_TITLE}>
        {READERS.map((line) => (
          <p key={line}>{line}</p>
        ))}
        <LegalLinks />
      </Card>
      <Connections />
      <TellTheTeam />
      <DebugSharing />
      <SecurityLog />
      <Card
        title="Account"
        label="Account"
        actions={
          <Button variant="secondary" onClick={() => void signOut()}>
            Sign out
          </Button>
        }
      >
        <p className="ps-muted">Signed in with your Sakha account.</p>
      </Card>
      <Card title="Delete account" tone="danger" label="Delete account">
        <p>
          This deletes everything Sakha holds about you, at once and for good. Download your data
          first from Knowledge if you want a copy.
        </p>
        <label className="app-field">
          <span className="app-label">Type delete to confirm</span>
          <input
            className="ps-input"
            value={confirmDelete}
            onChange={(e) => setConfirmDelete(e.target.value)}
          />
        </label>
        <div className="ps-card-actions">
          <Button
            variant="danger"
            disabled={confirmDelete.trim().toLowerCase() !== 'delete'}
            onClick={() => void deleteAccount()}
          >
            Delete my account
          </Button>
        </div>
      </Card>
    </>
  )
}
