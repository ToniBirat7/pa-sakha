import { type NativeModule, requireOptionalNativeModule } from 'expo'

// Quick capture from outside the app (#41), from modules/quick-capture: text shared to Sakha
// from another app, or a tap on the quick settings tile.

export type Incoming = { text: string } | { capture: true }

type Events = { onIncoming: () => void }

declare class QuickCaptureModule extends NativeModule<Events> {
  takeIncoming(): Incoming | null
  showKeyboard(): Promise<void>
}

// Absent in tests and on platforms without the native module: nothing ever arrives.
const native = requireOptionalNativeModule<QuickCaptureModule>('QuickCapture')

/** What arrived since the last call, once: a later call returns null. */
export const takeIncoming = (): Incoming | null => native?.takeIncoming() ?? null

/** Brings up the keyboard for the focused box, even while the window is still gaining focus. */
export const showKeyboard = (): void => void native?.showKeyboard()

/** Calls `onArrival` when something arrives while the app is open. */
export function listenForIncoming(onArrival: () => void): () => void {
  const subscription = native?.addListener('onIncoming', onArrival)
  return () => subscription?.remove()
}
