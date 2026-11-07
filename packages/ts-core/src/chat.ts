import type { Schemas } from './api'

type Message = Pick<Schemas['MessageOut'], 'role' | 'kind'>

/** Said under the person's own message while no reply to it has come. */
export const STILL_COMING = 'Sakha has not answered this yet. The answer will appear here.'

/** Said in its place once the screen has stopped looking: the API stopped trying before. */
export const NOT_COMING = 'Sakha did not answer this. Send it again when you are ready.'

/** Said in its place while a task is on the message (report 52 section 4): queued behind
 * the person's other turns, or running on past Talk's cap. */
export const ON_IT = 'Sakha is on it and will answer here.'

type TaskLike = Pick<Schemas['TaskOut'], 'status' | 'turn_id'>
type WorkLike = Pick<Schemas['TaskOut'], 'kind' | 'status' | 'finished_at'>

/** How long a finished piece of background work stays on the screen. */
export const WORK_SHOWN_MS = 2 * 60_000

// The work Sakha does on its own beside the conversation (report 52 section 4), as the chat
// screens say it: a dump's sorting, a picture's reading, the morning plan. Written here, never
// by a model; `held` (nothing to do, or waiting for a route) says nothing.
const WORK_LINES: Record<string, Partial<Record<string, string>>> = {
  sort: {
    running: 'Sakha is reading what you said into memory.',
    done: 'Sakha has read what you said into memory.',
    failed: 'Sakha could not read what you said into memory. It will try again.',
  },
  read: {
    running: 'Sakha is reading the picture you sent.',
    done: 'Sakha has read the picture you sent.',
    failed: 'Sakha could not read the picture you sent. It will try again.',
  },
  plan: {
    running: 'Sakha is writing your morning plan.',
    done: 'Your morning plan is ready in Today.',
    failed: 'Sakha could not write your morning plan.',
  },
}

/** What Sakha is doing beside the conversation, or has just done: the newest such task that
 * is running, or finished within `WORK_SHOWN_MS`; null when there is nothing to say. */
export function workLine(tasks: readonly WorkLike[], now = Date.now()): string | null {
  for (let i = tasks.length - 1; i >= 0; i--) {
    const task = tasks[i]
    if (!task) continue
    const line = WORK_LINES[task.kind]?.[task.status]
    if (!line) continue
    if (task.status === 'running') return line
    const finished = Date.parse(task.finished_at ?? '')
    if (!Number.isNaN(finished) && now - finished <= WORK_SHOWN_MS) return line
  }
  return null
}

/** The task answering the message `id`, if one is listed. */
export function taskFor<T extends TaskLike>(
  tasks: readonly T[],
  id: string | undefined,
): T | undefined {
  return id === undefined ? undefined : tasks.find((t) => t.turn_id === id)
}

/** The line under the person's last message while no reply has come: what its task is
 * doing, or that the screen is still looking, or that it has stopped. */
export function waitingLine(task: TaskLike | undefined, gaveUp: boolean): string {
  if (task?.status === 'queued' || task?.status === 'running') return ON_IT
  if (task?.status === 'held' || task?.status === 'failed') return NOT_COMING
  return gaveUp ? NOT_COMING : STILL_COMING
}

// Made once: a formatter is slow to build (on Hermes most of all), and these run for every
// message on every render.
const SENT = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const DAY = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })

/** When a message was sent, as the person's own device writes dates. */
export const sentAt = (at: string): string => SENT.format(new Date(at))

/** The divider above the first message of a day (report 39 section 3.1): "Today",
 * "Yesterday", or the day as "Thu 30 Oct", in the device's own time zone. */
export const dayDivider = (at: string, now: Date = new Date()): string => {
  const day = new Date(at)
  if (Number.isNaN(day.getTime())) return ''
  if (day.toDateString() === now.toDateString()) return 'Today'
  const yesterday = new Date(now)
  yesterday.setDate(yesterday.getDate() - 1)
  if (day.toDateString() === yesterday.toDateString()) return 'Yesterday'
  return DAY.format(day).replace(',', '')
}

/** How many messages one read of the conversation brings. */
export const CHAT_PAGE = 50

/** The conversation after its latest page was read again: what was read from further back
 * stays above it, and what the page no longer reaches is not dropped from the screen. */
export const withEarlier = <M extends { id: string; at: string }>(held: M[], latest: M[]): M[] => {
  const first = latest[0]
  if (!first) return []
  const joins = held.findIndex((m) => m.id === first.id)
  if (joins >= 0) return [...held.slice(0, joins), ...latest]
  const fresh = new Set(latest.map((m) => m.id))
  const from = Date.parse(first.at)
  return [...held.filter((m) => !fresh.has(m.id) && Date.parse(m.at) < from), ...latest]
}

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
 * stops while it is hidden and starts again, from the short wait, when it is shown. The half
 * hour is counted from `since`, when the owed message was sent: from each return, a message
 * days old was promised for another half hour every time the app came back. */
export function keepLooking(
  look: () => unknown,
  gaveUp?: () => void,
  since: number = Date.now(),
): () => void {
  if (Date.now() - since > LOOK_FOR_MS) {
    gaveUp?.()
    return () => {}
  }
  let looks = 0
  let timer: ReturnType<typeof setTimeout>
  const wait = () => {
    timer = setTimeout(() => {
      if (Date.now() - since > LOOK_FOR_MS) return gaveUp?.()
      look()
      looks += 1
      wait()
    }, lookAgainIn(looks))
  }
  wait()
  return () => clearTimeout(timer)
}
