import type { CloudSaid, DeviceFile, LiveVoice, Schemas } from '@pa-sakha/ts-core'
import type { Session } from '../session'

/** What the voice surfaces need of the session (the pill in the chat, A-93). */
export type VoiceSession = Pick<
  Session,
  'say' | 'approvals' | 'decide' | 'questions' | 'answer'
> & {
  voice?: (file: DeviceFile, id?: string) => Promise<Schemas['VoiceOut']>
  words?: (file: DeviceFile) => Promise<Schemas['WordsOut']>
  cloudSpeech?: (text: string, signal?: AbortSignal, waiting?: boolean) => Promise<CloudSaid>
  /** The live voice socket when this phone has it on, else null (`Session.live`). */
  live?: () => Promise<LiveVoice | null>
  /** Whether talking over Sakha stops it on this phone (`Session.bargeIn`, A-96). */
  bargeIn?: () => Promise<boolean>
  /** How much of a spoken reply was heard before it was talked over or stopped (V15). */
  heard?: (saidId: string, said: string) => Promise<void>
}
