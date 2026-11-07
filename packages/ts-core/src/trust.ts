import type { Schemas } from './api'

export const securityEmpty =
  'What you tell Sakha is sealed with a key of your own. If that key is ever changed, it is listed here. It has not been.'

export const sharingIntro =
  'If Sakha gets something wrong, you can let the team see your conversations for 7 days to fix it. They stay sealed with your key, every look at them is listed here, and stopping deletes them at once.'

const WHEN = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export const trustWhen = (at: string) => WHEN.format(new Date(at))

export const rotationLine = (rotation: Schemas['RotationOut']) =>
  rotation.finished
    ? 'Your content was sealed again under a new key.'
    : 'Your content is being sealed again under a new key.'

export const keptTurns = (count: number) =>
  count === 1 ? '1 conversation turn kept.' : `${count} conversation turns kept.`

export const readLine = (read: Schemas['ReadOut']) => `Read by ${read.operator}: ${read.reason}`

export const reportReasons = [
  { value: 'offensive', label: 'Offensive' },
  { value: 'wrong', label: 'Wrong' },
  { value: 'unsafe', label: 'Unsafe' },
  { value: 'other', label: 'Other' },
] as const satisfies ReadonlyArray<{ value: Schemas['ReportIn']['reason']; label: string }>

export const reportConsent =
  'Sending lets the Sakha team read this one reply and your note, nothing else from your chats or memory. Every read is listed in Settings under debug sharing. If this reply was in a hard moment, it is never read.'

export const reportReasonLabel = (reason: string) =>
  reportReasons.find((item) => item.value === reason)?.label ?? reason

export const reportLine = (report: Schemas['ReplyReportOut']) =>
  `${reportReasonLabel(report.reason)} - ${trustWhen(report.at)}${report.crisis ? ' - never readable' : report.read ? ' - read by the team' : ''}`

export const reportReadLine = (read: Schemas['ReportReadOut']) =>
  `Report read by ${read.operator}: ${read.reason} - ${trustWhen(read.at)}`

/** "Tell the team" (ADR 0039): a note for people, not for Sakha, so it says who reads it and
 * that nobody watches it arrive. */
export const TEAM_NOTE_MAX = 2000

export const teamIntro =
  'Something wrong, confusing or missing? Write to the people who make Sakha. Sakha never sees this. It is sealed with your key and read by hand, usually within a day.'

export const teamNotWatched =
  'Nobody watches these as they arrive. If you are in danger or thinking of harming yourself, call 1166 (free, 24 hours) or talk to Sakha.'

export const teamSent = 'Sent to the team. Thank you.'

export const teamRefused = (status: number) =>
  status === 429
    ? 'You have sent 10 notes today. Send more tomorrow.'
    : 'That note could not be sent. Try again.'
