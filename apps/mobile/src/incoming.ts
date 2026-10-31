import { type NativeModule, requireOptionalNativeModule } from 'expo'

// Quick capture and voice assistant invocation from outside the app (#41, ADR 0035),
// from modules/quick-capture: text shared to Sakha from another app, a tap on the quick
// settings tile, an app shortcut, or the Android digital assistant gesture (ROLE_ASSISTANT).

export type Incoming = { text: string } | { capture: true } | { listen: true }

type Events = { onIncoming: () => void }

declare class QuickCaptureModule extends NativeModule<Events> {
  takeIncoming(): Incoming | null
}

// Absent in tests and on platforms without the native module: nothing ever arrives.
const native = requireOptionalNativeModule<QuickCaptureModule>('QuickCapture')

/** What arrived since the last call, once: a later call returns null. */
export const takeIncoming = (): Incoming | null => native?.takeIncoming() ?? null

/** Calls `onArrival` when something arrives while the app is open. */
export function listenForIncoming(onArrival: () => void): () => void {
  const subscription = native?.addListener('onIncoming', onArrival)
  return () => subscription?.remove()
}
