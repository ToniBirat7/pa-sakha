import { BUSY, UNREACHABLE } from '@pa-sakha/ts-core'
import { Button } from '@pa-sakha/ui'
import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import { api, SIGNED_OUT } from './api'
import { AdultGate } from './pages/AdultGate'
import { Chat } from './pages/Chat'
import { Memory } from './pages/Memory'
import { Onboarding } from './pages/Onboarding'
import { Settings } from './pages/Settings'
import { SignIn } from './pages/SignIn'
import { Today } from './pages/Today'
import { Link, navigate, usePath } from './router'
import { syncThemeColor } from './theme'
import { VoiceHome } from './voice/VoiceHome'

type Stage = 'loading' | 'signed-out' | 'adult' | 'onboarding' | 'ready' | 'unreachable'

// The places, in the drawer's order (report 39 section 3.5, the web after the phone): the chat
// is home; Live is opened from the chat's composer, never from here; Settings is the account
// row at the bottom.
const DESTINATIONS = [
  { path: '/', label: 'Chat', key: '1' },
  { path: '/today', label: 'Today', key: '2' },
  { path: '/knowledge', label: 'Knowledge', key: '3' },
] as const
const LIVE = '/live'
const PAGES = [
  ...DESTINATIONS,
  { path: '/settings', label: 'Settings' },
  { path: LIVE, label: 'Live' },
] as const
// Old addresses: the chat was /chat and the voice home /, Knowledge was /memory.
const MOVED: Record<string, string> = { '/chat': '/', '/memory': '/knowledge' }

const ICONS: Record<string, ReactNode> = {
  Today: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4" />
    </>
  ),
  Chat: <path d="M4 5.5h16v10H9l-5 4z" />,
  Knowledge: (
    <>
      <path d="M4 5.5C6.5 4 9.5 4 12 5.5v13C9.5 17 6.5 17 4 18.5z" />
      <path d="M20 5.5C17.5 4 14.5 4 12 5.5v13c2.5-1.5 5.5-1.5 8 0z" />
    </>
  ),
}

/** Whether a key press belongs to a field, so it is not a shortcut. */
function typing(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null
  return !!el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))
}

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
    if (stage !== 'ready' || PAGES.some((p) => p.path === path)) return
    navigate(MOVED[path] ?? '/')
  }, [stage, path])

  // Keys 1 to 3 move between the destinations, unless a field has them. Not on the voice
  // home, whose numbered choices take the digits (pressing 1 for the first ended the talk).
  useEffect(() => {
    if (stage !== 'ready' || path === LIVE) return
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.altKey || e.ctrlKey || e.metaKey || typing(e.target)) return
      const to = DESTINATIONS.find((d) => d.key === e.key)
      if (to) navigate(to.path)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [stage, path])

  // A page changed without a load: say which page it is, and move focus to it, or a screen
  // reader stays on the link that was pressed and the tab keeps the old name (report 29, C8).
  const main = useRef<HTMLElement>(null)
  const shown = useRef('')
  useEffect(() => {
    const page = stage === 'ready' ? PAGES.find((p) => p.path === path) : undefined
    document.title = page ? `${page.label} - Sakha` : 'Sakha'
    if (page && shown.current && shown.current !== page.path) {
      // Focus alone scrolls main's top to the screen's top, under the sticky bar; a new page
      // opens at its top instead (the chat then scrolls itself to the newest message).
      main.current?.focus({ preventScroll: true })
      window.scrollTo(0, 0)
    }
    if (page) shown.current = page.path
  }, [stage, path])

  const leave = (message: string) => {
    setNotice(message)
    setStage('signed-out')
  }

  const ready = stage === 'ready'
  const talking = ready && path === LIVE
  // On a narrow screen the places are in a drawer, closed until the menu button opens it and
  // closed again once a place is picked; from 960px they are a sidebar that stays.
  const [drawer, setDrawer] = useState(false)
  // Picking a place closes it (the links do), and so does any other change of page, such as
  // the back button.
  // biome-ignore lint/correctness/useExhaustiveDependencies: a new page is the reason to close
  useEffect(() => setDrawer(false), [path])
  const menu = useRef<HTMLButtonElement>(null)
  const nav = useRef<HTMLElement>(null)
  // An open drawer is a modal: focus goes into it, Escape closes it and gives focus back to the
  // menu button, the page behind is inert, and a window widened to the sidebar closes it.
  useEffect(() => {
    if (!drawer) return
    nav.current?.querySelector<HTMLElement>('a')?.focus()
    const wide = window.matchMedia('(min-width: 960px)')
    const close = () => setDrawer(false)
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setDrawer(false)
      menu.current?.focus()
    }
    window.addEventListener('keydown', onKey)
    wide.addEventListener('change', close)
    return () => {
      window.removeEventListener('keydown', onKey)
      wide.removeEventListener('change', close)
    }
  }, [drawer])
  // The browser's bar goes night with the voice home and back with the page.
  // biome-ignore lint/correctness/useExhaustiveDependencies: `talking` sets data-night
  useEffect(() => syncThemeColor(), [talking])
  const openLive = () => {
    setByTap(true)
    navigate(LIVE)
  }

  return (
    <div
      className={`shell${ready ? ' shell-ready' : ''}${talking ? ' shell-talk' : ''}${drawer ? ' shell-drawer-open' : ''}`}
      data-night={talking ? '' : undefined}
    >
      <header className="shell-top">
        {ready ? (
          <button
            type="button"
            ref={menu}
            className="shell-menu"
            aria-label="Menu"
            aria-expanded={drawer}
            aria-controls="shell-nav"
            onClick={() => setDrawer((open) => !open)}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M4 8h16M4 16h11" />
            </svg>
          </button>
        ) : null}
        <span className="shell-brand">Sakha</span>
      </header>
      {ready ? (
        <>
          {/* The dimmed chat behind an open drawer closes it, as in the phone app. */}
          {drawer ? (
            <button
              type="button"
              className="shell-scrim"
              aria-label="Close menu"
              onClick={() => setDrawer(false)}
            />
          ) : null}
          <nav className="shell-nav" id="shell-nav" aria-label="Main" ref={nav}>
            {DESTINATIONS.map((d) => (
              <Link
                key={d.path}
                to={d.path}
                className="shell-dest"
                onClick={() => setDrawer(false)}
                aria-label={d.label}
                aria-keyshortcuts={d.key}
              >
                <span className="shell-icon">
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    {ICONS[d.label]}
                  </svg>
                </span>
                <span className="shell-label">{d.label}</span>
                <kbd className="shell-key">{d.key}</kbd>
              </Link>
            ))}
            <Link
              to="/settings"
              className="shell-dest shell-account"
              onClick={() => setDrawer(false)}
              aria-label="Settings"
            >
              <span className="shell-icon">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <circle cx="12" cy="9" r="3.5" />
                  <path d="M5 19.5c1.4-3.2 4-4.8 7-4.8s5.6 1.6 7 4.8" />
                </svg>
              </span>
              <span className="shell-label">Settings</span>
            </Link>
          </nav>
        </>
      ) : null}
      <main
        className={
          talking
            ? 'shell-main shell-main-talk'
            : ready && path === '/'
              ? 'shell-main shell-main-chat'
              : 'shell-main'
        }
        ref={main}
        tabIndex={-1}
        inert={drawer}
      >
        {talking ? <VoiceHome key={String(byTap)} listenAtOnce={byTap} /> : null}
        {stage === 'loading' ? <p className="ps-muted">Loading…</p> : null}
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
        {stage === 'ready' && path === '/' ? <Chat onLive={openLive} /> : null}
        {stage === 'ready' && path === '/knowledge' ? <Memory /> : null}
        {stage === 'ready' && path === '/settings' ? <Settings onLeave={leave} /> : null}
      </main>
    </div>
  )
}
