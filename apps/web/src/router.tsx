import { type AnchorHTMLAttributes, type MouseEvent, useSyncExternalStore } from 'react'

// Four pages do not need a router library: the path is the state, history is the store.
const subscribe = (notify: () => void) => {
  window.addEventListener('popstate', notify)
  return () => window.removeEventListener('popstate', notify)
}

export function usePath(): string {
  return useSyncExternalStore(subscribe, () => window.location.pathname)
}

export function navigate(to: string): void {
  if (to === window.location.pathname) return
  window.history.pushState(null, '', to)
  window.dispatchEvent(new PopStateEvent('popstate'))
}

export function Link({
  to,
  onClick: also,
  ...props
}: AnchorHTMLAttributes<HTMLAnchorElement> & { to: string }) {
  const path = usePath()
  const onClick = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return
    event.preventDefault()
    also?.(event)
    navigate(to)
  }
  return (
    <a href={to} aria-current={path === to ? 'page' : undefined} onClick={onClick} {...props} />
  )
}
