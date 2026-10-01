import type { ApiClient, Schemas } from './api'

/** The file types v1 reads (ADR 0025): PDFs with a text layer, Word, plain text, Markdown. */
export const DOCUMENT_TYPES = '.pdf,.docx,.txt,.md,application/pdf,text/plain,text/markdown'

/** Uploads one file as multipart form data. `mine`: the person wrote it, so it is sorted like
 * a dump; otherwise it is someone else's words, kept for the quarantined reader in chat. */
export async function uploadDocument(
  api: ApiClient,
  file: Blob,
  name: string,
  mine: boolean,
  timezone: string,
): Promise<{ data?: Schemas['StoredOut']; error?: unknown; response: Response }> {
  const body = { file: '', mine, timezone }
  return api.POST('/v1/documents', {
    body,
    bodySerializer: () => {
      const form = new FormData()
      form.append('file', file, name)
      form.append('mine', String(mine))
      form.append('timezone', timezone)
      return form
    },
  })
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
