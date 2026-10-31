import { BUSY, UNREACHABLE } from '@pa-sakha/ts-core'
import { Button } from '@pa-sakha/ui'
import { useCallback, useEffect, useRef, useState } from 'react'
import { api, SIGNED_OUT } from './api'
import { AdultGate } from './pages/AdultGate'
import { Chat } from './pages/Chat'
import { Memory } from './pages/Memory'
import { Onboarding } from './pages/Onboarding'
import { Settings } from './pages/Settings'
import { SignIn } from './pages/SignIn'
import { Today } from './pages/Today'
import { Link, navigate, usePath } from './router'
import { VoiceHome } from './voice/VoiceHome'

type Stage = 'loading' | 'signed-out' | 'adult' | 'onboarding' | 'ready' | 'unreachable'

const PAGES = [
  { path: '/', label: 'Talk' },
  { path: '/today', label: 'Today' },
  { path: '/chat', label: 'Chat' },
  { path: '/memory', label: 'Memory' },
  { path: '/settings', label: 'Settings' },
] as const

export function App() {
  const [stage, setStage] = useState<Stage>('loading')
  const [notice, setNotice] = useState('')
  const [why, setWhy] = useState('')
  // Arrived at the voice home by a tap: listen at once (a tap also lets the page speak).
  const [byTap, setByTap] = useState(false)
  const path = usePath()

  // Only a 401 means signed out. A busy API (503, 429) or no answer at all is neither that
  // nor a new account: it used to show the sign-in page, or the first-run questions to
  // someone who had answered them, or "Loading" for good.
  const refresh = useCallback(async () => {
    const away = (reason: string) => {
      setWhy(reason)
      setStage('unreachable')
    }
    setStage('loading')
    try {
      const me = await api.GET('/v1/me')
      if (me.response.status === 401) return setStage('signed-out')
      if (!me.data) return away(BUSY)
      if (!me.data.adult_confirmed) return setStage('adult')
      const interview = await api.GET('/v1/onboarding')
      if (interview.response.status === 401) return setStage('signed-out')
      if (!interview.data) return away(BUSY)
      setStage(interview.data.done ? 'ready' : 'onboarding')
    } catch {
      away(UNREACHABLE)
    }
  }, [])

  useEffect(() => {
    void refresh()
    const signedOut = () => setStage('signed-out')
    window.addEventListener(SIGNED_OUT, signedOut)
    return () => window.removeEventListener(SIGNED_OUT, signedOut)
  }, [refresh])

  useEffect(() => {
    if (stage === 'ready' && !PAGES.some((p) => p.path === path)) navigate('/')
  }, [stage, path])

  // A page changed without a load: say which page it is, and move focus to it, or a screen
  // reader stays on the link that was pressed and the tab keeps the old name (report 29, C8).
  const main = useRef<HTMLElement>(null)
  const shown = useRef('')
  useEffect(() => {
    const page = stage === 'ready' ? PAGES.find((p) => p.path === path) : undefined
    document.title = page ? `${page.label} - Sakha` : 'Sakha'
    if (page && shown.current && shown.current !== page.path) main.current?.focus()
    if (page) shown.current = page.path
  }, [stage, path])

  const leave = (message: string) => {
    setNotice(message)
    setStage('signed-out')
  }

  const talk = () => {
    setByTap(true)
    navigate('/')
  }

  if (stage === 'ready' && path === '/')
    return <VoiceHome key={String(byTap)} listenAtOnce={byTap} />

  return (
    <>
      <header className="app-header">
        <div className="app-header-inner">
          <span className="app-brand">Sakha</span>
          {stage === 'ready' ? (
            <nav className="app-nav" aria-label="Main">
              {PAGES.filter((p) => p.path !== '/').map((p) => (
                <Link key={p.path} to={p.path}>
                  {p.label}
                </Link>
              ))}
            </nav>
          ) : null}
        </div>
      </header>
      <main className="app-main" ref={main} tabIndex={-1}>
        {stage === 'loading' ? <p className="ps-muted">Loading</p> : null}
        {stage === 'unreachable' ? (
          <div role="alert">
            <p>{why}</p>
            <Button onClick={() => void refresh()}>Try again</Button>
          </div>
        ) : null}
        {stage === 'signed-out' ? <SignIn notice={notice} /> : null}
        {stage === 'adult' ? <AdultGate onDone={refresh} /> : null}
        {stage === 'onboarding' ? (
          <Onboarding
            onDone={() => {
              navigate('/today')
              return refresh()
            }}
          />
        ) : null}
        {stage === 'ready' && path === '/today' ? <Today /> : null}
        {stage === 'ready' && path === '/chat' ? <Chat /> : null}
        {stage === 'ready' && path === '/memory' ? <Memory /> : null}
        {stage === 'ready' && path === '/settings' ? <Settings onLeave={leave} /> : null}
      </main>
      {stage === 'ready' ? (
        <button type="button" className="app-voice-fab" onClick={talk} aria-label="Talk to Sakha">
          <span className="app-voice-fab-flame" aria-hidden="true" />
        </button>
      ) : null}
    </>
  )
}
