// The sign-in redirect (ADR 0019) is read by the browser session in src/session.ts, not by a
// screen: without this, Expo Router would also try to open `/oauth/callback` and show
// "Unmatched Route". Stay where the app is, or open home if the redirect launched it.
export function redirectSystemPath({ path, initial }: { path: string; initial: boolean }) {
  if (!path.includes('oauth/callback')) return path
  return initial ? '/' : null
}
