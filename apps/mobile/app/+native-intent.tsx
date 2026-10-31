// The sign-in redirect (ADR 0019) and the voice assistant shortcut (ADR 0035) are read by
// src/session.ts and QuickCaptureModule, not by a separate route screen: without this, Expo
// Router would try to open `/oauth/callback` or `/listen` and show "Unmatched Route".
export function redirectSystemPath({ path, initial }: { path: string; initial: boolean }) {
  const handledInPlace = path.includes('oauth/callback') || /(?:^|\/)listen(?:$|\?)/.test(path)
  if (!handledInPlace) return path
  return initial ? '/' : null
}
