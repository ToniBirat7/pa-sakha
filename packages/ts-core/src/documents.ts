import type { ApiClient, Schemas } from './api'

/** The file types v1 takes (ADR 0025): PDFs with a text layer, Word, plain text, Markdown,
 * and pictures, which are kept as a cleaned copy and not read yet (A-48). */
export const DOCUMENT_TYPES =
  '.pdf,.docx,.txt,.md,.jpg,.jpeg,.png,.webp,application/pdf,text/plain,text/markdown,image/jpeg,image/png,image/webp'

const DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'

/** The same types for a phone's file picker. */
export const DOCUMENT_MIME_TYPES = [
  'application/pdf',
  DOCX,
  'text/plain',
  'text/markdown',
  'image/jpeg',
  'image/png',
  'image/webp',
]

/** A file as a phone hands it over: where it is on the device, not its bytes. */
/** A file on the phone. Expo's fetch sends a file part only from its `bytes()`, not its `uri`. */
export type DeviceFile = {
  uri: string
  name: string
  type: string
  bytes?: () => Promise<Uint8Array>
}

/** The type Sakha reads a file as, by its name: browsers and phones report none, or one of
 * several, for Markdown and Word files. Undefined for a name v1 does not read. */
export function documentType(name: string): string | undefined {
  const extension = name.slice(name.lastIndexOf('.') + 1).toLowerCase()
  return { pdf: 'application/pdf', docx: DOCX, txt: 'text/plain', md: 'text/markdown' }[extension]
}

/** Uploads one file as multipart form data. `mine`: the person wrote it, so it is sorted like
 * a dump; otherwise it is someone else's words, kept for the quarantined reader in chat. */
export async function uploadDocument(
  api: ApiClient,
  file: Blob | DeviceFile,
  name: string,
  mine: boolean,
  timezone: string,
): Promise<{ data?: Schemas['StoredOut']; error?: unknown; response: Response }> {
  const body = { file: '', mine, timezone }
  const type = documentType(name)
  return api.POST('/v1/documents', {
    body,
    bodySerializer: () => {
      const form = new FormData()
      if ('uri' in file) {
        // React Native sends the file at this path; its FormData takes no Blob here.
        form.append('file', { ...file, name, type: type ?? file.type } as unknown as Blob)
      } else {
        form.append(
          'file',
          type && file.type !== type ? file.slice(0, file.size, type) : file,
          name,
        )
      }
      form.append('mine', String(mine))
      form.append('timezone', timezone)
      return form
    },
  })
}

/** Keeps a snapshot of the page behind a link: the server fetches it once, and it is always
 * someone else's words, read only in chat. */
export async function keepLink(
  api: ApiClient,
  url: string,
): Promise<{ data?: Schemas['StoredOut']; error?: unknown; response: Response }> {
  return api.POST('/v1/links', { body: { url } })
}

/** A link as a short name for a note: its site, or the text itself when it is no address. */
export function linkName(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

/** Whether a file's name says it is a picture the API keeps (JPEG, PNG, WebP). */
export const isPicture = (name: string): boolean => /\.(jpe?g|png|webp)$/i.test(name)

/** What to tell the person once a file is kept. A picture is read after it is kept, by a
 * model that keeps nothing, so at this moment it has no text and that is not a fault. */
export function keptNote(name: string, stored: Schemas['StoredOut']): string {
  if (stored.status === 'no_text' && isPicture(name))
    return `Kept ${name}. Sakha reads a picture a little after it is kept. Ask about it in Chat then, and check any number against the picture.`
  if (stored.status === 'no_text')
    return `Kept ${name}. It has no text Sakha can read yet (a scan).`
  if (stored.status === 'failed') return `Kept ${name}, but Sakha could not read it.`
  return stored.queued
    ? `Kept ${name}. Sakha is sorting it like anything you say.`
    : `Kept ${name}. Ask about it in Chat.`
}

/** "3 pages, from someone else" and the like, for a list of documents. */
export function documentMeta(doc: Schemas['DocumentOut']): string {
  const pages = doc.pages === 1 ? '1 page' : `${doc.pages} pages`
  const who = doc.mine ? 'yours' : 'from someone else'
  const state =
    doc.status === 'no_text'
      ? ', no text to read yet'
      : doc.status === 'failed'
        ? ', unreadable'
        : ''
  // Text nobody could see on the page (white, tiny, covered) or invisible characters.
  const hidden =
    doc.hidden_chars > 0
      ? `, ${doc.hidden_chars} hidden ${doc.hidden_chars === 1 ? 'character' : 'characters'} left out`
      : ''
  return `${pages}, ${who}${state}${hidden}`
}
