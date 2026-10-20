import type { Schemas } from './api'

export const securityEmpty =
  'What you tell Sakha is sealed with a key of your own. If that key is ever changed, it is listed here. It has not been.'

export const sharingIntro =
  'If Sakha gets something wrong, you can let the team see your conversations for 7 days to fix it. They stay sealed with your key, every look at them is listed here, and stopping deletes them at once.'

export const trustWhen = (at: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(at),
  )

export const rotationLine = (rotation: Schemas['RotationOut']) =>
  rotation.finished
    ? 'Your content was sealed again under a new key.'
    : 'Your content is being sealed again under a new key.'

export const keptTurns = (count: number) =>
  count === 1 ? '1 conversation turn kept.' : `${count} conversation turns kept.`

export const readLine = (read: Schemas['ReadOut']) => `Read by ${read.operator}: ${read.reason}`
