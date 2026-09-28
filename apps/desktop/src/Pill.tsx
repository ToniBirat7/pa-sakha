import { Button, CapturePill } from '@pa-sakha/ui'
import { listen } from '@tauri-apps/api/event'
import { type KeyboardEvent, useCallback, useEffect, useRef, useState } from 'react'
import { acceleratorFrom, native, type Status, viewFor } from './native'

const SHOWN_FOR_MS = 1200

export function Pill() {
  const [status, setStatus] = useState<Status | null>(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [adult, setAdult] = useState(false)
  const [recording, setRecording] = useState(false)
  const recorder = useRef<HTMLDivElement>(null)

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
      setNote('')
      setRecording(false)
      void refresh()
    })
    const hotkey = listen('pill-hotkey', () => {
      setNote('')
      setRecording(true)
      void refresh()
    })
    return () => {
      void shown.then((stop) => stop())
      void hotkey.then((stop) => stop())
    }
  }, [refresh])

  useEffect(() => {
    if (recording) recorder.current?.focus()
  }, [recording])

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
      setTimeout(() => {
        setNote('')
        void native.hide()
      }, SHOWN_FOR_MS)
    } catch (e) {
      setNote(String(e))
      throw e // keeps the text in the box
    } finally {
      setBusy(false)
    }
  }

  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    if (recording) void record(event)
    else if (event.key === 'Escape') void native.hide()
  }

  const view = viewFor(status)
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: Escape anywhere in the pill tucks it away
    <div className="pill" onKeyDown={onKey}>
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
      {!recording && view === 'capture' ? (
        <CapturePill
          onSubmit={send}
          busy={busy}
          placeholder="What's on your mind? Enter sends, Esc hides."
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
