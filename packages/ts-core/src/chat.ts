import type { Schemas } from './api'

type Message = Pick<Schemas['MessageOut'], 'role' | 'kind'>

/** Said under the person's own message while no reply to it has come. */
export const STILL_COMING = 'Sakha has not answered this yet. The answer will appear here.'

/** Whether the conversation still owes the person a reply, so the screen should look again:
 * the last message is a hold (every model was busy), or it is the person's own, which is what
 * a turn cut short by a crash or a deploy leaves behind. The API answers both later. */
export function awaitsReply(messages: readonly Message[]): boolean {
  const last = messages.at(-1)
  return last !== undefined && (last.kind === 'held' || last.role === 'user')
}
