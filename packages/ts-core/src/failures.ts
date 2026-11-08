// What a person is told when a request fails, the same on every client. The API's own word
// for a full house is "busy" and a browser's for no connection is "Failed to fetch"; neither
// is something to show.

export const BUSY = 'Sakha is busy. Try again in a moment.'
export const UNREACHABLE = 'Sakha is unreachable. Check your connection and try again.'
const OTHER = 'Something went wrong. Try again.'

/** What to say for an answer with this error status, given the API's own reason if it had
 * one. A 429 or 503 is the API asking to come back; anything from 500 up says nothing a
 * person can act on. */
export function statusText(status: number, reason?: string): string {
  if (status === 429 || status === 503) return BUSY
  if (status >= 500) return OTHER
  return reason ?? OTHER
}

/** What to say for something thrown while asking: no answer at all (a failed fetch is a
 * TypeError, a request past its limit a TimeoutError) or an error that has its own words. */
export function failureText(error: unknown): string {
  if (!(error instanceof Error)) return OTHER
  if (error instanceof TypeError || error.name === 'TimeoutError' || error.name === 'AbortError')
    return UNREACHABLE
  return error.message || OTHER
}

/** Over a capture that is stored and still not sorted after a minute, and under it: the
 * screen has stopped looking, so "Sorting" would be said for good (report 29, C7). */
export const UNSORTED = 'Kept, not sorted yet'
export const UNSORTED_NOTE =
  'Sorting is taking longer than usual. Nothing is lost: it will be sorted, and what it becomes will be under Open items.'

/** What to say once the person has approved or rejected a card (ADR 0010): the action may
 * have run, failed, or no longer be the one that was asked for. `status` is the API's. */
export function decisionText(status: string, approved: boolean): string {
  if (status === 'executed') return 'Done.'
  // After a crisis Sakha's actions pause for a while: the card is not used up.
  if (status === 'pending') return 'Not now: Sakha has paused its actions for a while. This waits.'
  if (status === 'failed')
    return 'Sakha tried and could not do that. Ask again if you still want it.'
  if (!approved) return 'Left undone.'
  return 'Not done: the request expired or changed after it was asked.'
}
