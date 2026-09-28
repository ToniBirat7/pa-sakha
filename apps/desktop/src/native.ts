import { invoke } from '@tauri-apps/api/core'

// The pill's only way out: commands in src-tauri/src/lib.rs, which hold the tokens.
export type Status = { signed_in: boolean; adult: boolean; muted: boolean; hotkey: string }
export type Dump = { id: string; status: string; message: string }

export type View = 'loading' | 'sign-in' | 'adult' | 'capture'

export function viewFor(status: Status | null): View {
  if (status === null) return 'loading'
  if (!status.signed_in) return 'sign-in'
  return status.adult ? 'capture' : 'adult'
}

export const native = {
  status: () => invoke<Status>('status'),
  signIn: () => invoke<Status>('sign_in'),
  confirmAdult: () => invoke<Status>('confirm_adult'),
  capture: (text: string) => invoke<Dump>('capture', { text }),
  signOut: () => invoke<Status>('sign_out'),
  hide: () => invoke<void>('hide'),
}
