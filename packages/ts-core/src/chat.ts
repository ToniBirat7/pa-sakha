import type { Schemas } from './api'

type Message = Pick<Schemas['MessageOut'], 'role' | 'kind'>

/** Said under the person's own message while no reply to it has come. */
export const STILL_COMING = 'Sakha has not answered this yet. The answer will appear here.'

/** Said in its place once the screen has stopped looking: the API stopped trying before. */
export const NOT_COMING = 'Sakha did not answer this. Send it again when you are ready.'

/** Whether the conversation still owes the person a reply, so the screen should look again:
 * the last message is a hold (every model was busy), or it is the person's own, which is what
 * a turn cut short by a crash or a deploy leaves behind. The API answers both later. */
export function awaitsReply(messages: readonly Message[]): boolean {
  const last = messages.at(-1)
  return last !== undefined && (last.kind === 'held' || last.role === 'user')
}

/** The first look for a late reply comes after this long; each wait after it is half as long
 * again, up to the longest, and the screen gives up after the API has (half an hour). */
export const LOOK_FIRST_MS = 5_000
export const LOOK_LONGEST_MS = 60_000
export const LOOK_FOR_MS = 35 * 60_000

/** How long to wait before look number `looks`, counted from zero. */
export function lookAgainIn(looks: number): number {
  return Math.min(LOOK_LONGEST_MS, Math.round(LOOK_FIRST_MS * 1.5 ** looks))
}

/** Calls `look` again and again while a reply is owed, less often as time passes: about forty
 * looks in the half hour instead of one every five seconds, and then `gaveUp` once, so the
 * screen can stop promising. Returns how to stop. A screen
 * stops while it is hidden and starts again, from the short wait, when it is shown. */
export function keepLooking(look: () => unknown, gaveUp?: () => void): () => void {
  const started = Date.now()
  let looks = 0
  let timer: ReturnType<typeof setTimeout>
  const wait = () => {
    timer = setTimeout(() => {
      if (Date.now() - started > LOOK_FOR_MS) return gaveUp?.()
      look()
      looks += 1
      wait()
    }, lookAgainIn(looks))
  }
  wait()
  return () => clearTimeout(timer)
}
