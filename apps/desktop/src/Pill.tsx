import { Button, CapturePill } from '@pa-sakha/ui'
import { listen } from '@tauri-apps/api/event'
import { getCurrentWebview } from '@tauri-apps/api/webview'
import { type KeyboardEvent, useCallback, useEffect, useRef, useState } from 'react'
import { acceleratorFrom, fileName, keptNote, native, type Status, viewFor } from './native'

const SHOWN_FOR_MS = 1200

export function Pill() {
  const [status, setStatus] = useState<Status | null>(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [adult, setAdult] = useState(false)
  const [recording, setRecording] = useState(false)
  const [dropped, setDropped] = useState<string | null>(null) // the path of a file to keep
  const [mine, setMine] = useState(false)
  const [over, setOver] = useState(false)
  const [given, setGiven] = useState('') // kept earlier, refused since: back in the box
  const recorder = useRef<HTMLDivElement>(null)
  const keeper = useRef<HTMLDivElement>(null)
  // The hide after a capture, put off while the person is back at the pill: shown again, a
  // key pressed or a file dropped within the moment the note stays up.
  const hiding = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const stay = useCallback(() => clearTimeout(hiding.current), [])
  const tuckAway = () => {
    stay()
    hiding.current = setTimeout(() => {
      setNote('')
      void native.hide()
    }, SHOWN_FOR_MS)
  }

  const refresh = useCallback(async () => {
    try {
      setStatus(await native.status())
    } catch (e) {
      setNote(String(e))
    }
  }, [])

  useEffect(() => {
    void refresh()
    const shown = listen('pill-shown', () => {
      stay()
      setNote('')
      setRecording(false)
      setDropped(null)
      void refresh()
    })
    const hotkey = listen('pill-hotkey', () => {
      stay()
      setNote('')
      setRecording(true)
      void refresh()
    })
    const refused = listen<string>('pill-refused', ({ payload }) => {
      stay()
      setRecording(false)
      setDropped(null)
      setGiven(payload)
      setNote('Sakha could not take something you wrote earlier. It is back in the box.')
      void refresh()
    })
    const drop = getCurrentWebview().onDragDropEvent(({ payload }) => {
      setOver(payload.type === 'enter' || payload.type === 'over')
      if (payload.type !== 'drop' || payload.paths.length === 0) return
      stay()
      setDropped(payload.paths[0] ?? null)
      setMine(false)
      setNote(payload.paths.length > 1 ? 'One file at a time: this is the first.' : '')
    })
    return () => {
      void shown.then((stop) => stop())
      void hotkey.then((stop) => stop())
      void refused.then((stop) => stop())
      void drop.then((stop) => stop())
      stay()
    }
  }, [refresh, stay])

  useEffect(() => {
    if (recording) recorder.current?.focus()
  }, [recording])

  useEffect(() => {
    if (dropped) keeper.current?.focus() // so Enter keeps the file and Esc lets it go
  }, [dropped])

  const record = async (event: KeyboardEvent<HTMLDivElement>) => {
    event.preventDefault()
    if (event.key === 'Escape') {
      setRecording(false)
      return
    }
    const accelerator = acceleratorFrom(event)
    if (!accelerator || busy) return
    setBusy(true)
    try {
      const next = await native.setHotkey(accelerator)
      setStatus(next)
      setRecording(false)
      setNote(`Sakha now opens with ${next.hotkey}.`)
    } catch (e) {
      setNote(String(e))
    } finally {
      setBusy(false)
    }
  }

  const run = async (work: () => Promise<Status>) => {
    setBusy(true)
    setNote('')
    try {
      setStatus(await work())
    } catch (e) {
      setNote(String(e))
    } finally {
      setBusy(false)
    }
  }

  const send = async (text: string) => {
    setBusy(true)
    try {
      const dump = await native.capture(text)
      setNote(dump.message)
      tuckAway()
    } catch (e) {
      setNote(String(e))
      throw e // keeps the text in the box
    } finally {
      setBusy(false)
    }
  }

  const keep = async () => {
    if (!dropped || busy) return
    setBusy(true)
    setNote('')
    try {
      setNote(keptNote(await native.upload(dropped, mine), fileName(dropped)))
      setDropped(null)
      tuckAway()
    } catch (e) {
      setNote(String(e))
    } finally {
      setBusy(false)
    }
  }

  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== 'Escape') stay()
    if (recording) void record(event)
    else if (dropped && event.key === 'Enter' && !(event.target instanceof HTMLButtonElement))
      void keep()
    else if (event.key !== 'Escape') return
    else if (dropped) setDropped(null)
    else void native.hide()
  }

  const view = viewFor(status)
  const capturing = !recording && view === 'capture'
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: Escape anywhere in the pill tucks it away
    <div className={over && capturing ? 'pill pill-over' : 'pill'} onKeyDown={onKey}>
      {recording ? (
        <div className="pill-row pill-recorder" ref={recorder} tabIndex={-1}>
          <span>Press the new shortcut for Sakha. Esc keeps {status?.hotkey}.</span>
        </div>
      ) : null}
      {!recording && view === 'loading' ? <p className="ps-muted">Sakha</p> : null}
      {!recording && view === 'sign-in' ? (
        <div className="pill-row">
          <span>Sign in once, then press {status?.hotkey} from anywhere.</span>
          <Button disabled={busy} onClick={() => void run(native.signIn)}>
            {busy ? 'Waiting for the browser' : 'Sign in'}
          </Button>
          {busy ? (
            <Button variant="ghost" onClick={() => void native.cancelSignIn()}>
              Cancel
            </Button>
          ) : null}
        </div>
      ) : null}
      {!recording && view === 'adult' ? (
        <div className="pill-row">
          <label className="pill-check">
            <input type="checkbox" checked={adult} onChange={(e) => setAdult(e.target.checked)} />
            <span>I am 18 or older</span>
          </label>
          <Button disabled={!adult || busy} onClick={() => void run(native.confirmAdult)}>
            Continue
          </Button>
        </div>
      ) : null}
      {capturing && dropped ? (
        <div className="pill-row pill-recorder" ref={keeper} tabIndex={-1}>
          <span className="pill-file">{fileName(dropped)}</span>
          <label className="pill-check">
            <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />
            <span>I wrote this</span>
          </label>
          <Button disabled={busy} onClick={() => void keep()}>
            {busy ? 'Keeping' : 'Keep'}
          </Button>
        </div>
      ) : null}
      {capturing && !dropped ? (
        <CapturePill
          onSubmit={send}
          busy={busy}
          given={given}
          placeholder="What's on your mind? Enter sends, Esc hides. Drop a file to keep it."
        />
      ) : null}
      {note ? (
        <p className="pill-note" role="status">
          {note}
        </p>
      ) : null}
    </div>
  )
}
