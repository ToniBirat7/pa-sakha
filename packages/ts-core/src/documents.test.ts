import { describe, expect, it } from 'vitest'
import { CSRF_HEADER, createApi } from './api'
import { documentMeta, uploadDocument } from './documents'

describe('documents', () => {
  it('uploads a file as multipart form data with the CSRF header', async () => {
    let seen: Request | null = null
    const api = createApi({
      baseUrl: 'http://api.test',
      fetch: async (input: RequestInfo | URL) => {
        seen = input as Request
        return new Response(
          JSON.stringify({
            id: 'd1',
            pages: 1,
            status: 'extracted',
            hidden_chars: 0,
            queued: true,
          }),
          { headers: { 'content-type': 'application/json' } },
        )
      },
    })
    const { data } = await uploadDocument(
      api,
      new Blob(['plan']),
      'plan.txt',
      true,
      'Asia/Kathmandu',
    )
    expect(data?.queued).toBe(true)
    const request = seen as unknown as Request
    expect(request.headers.get(CSRF_HEADER)).toBe('1')
    const form = await request.formData()
    expect(form.get('mine')).toBe('true')
    expect(form.get('timezone')).toBe('Asia/Kathmandu')
    expect((form.get('file') as File).name).toBe('plan.txt')
  })

  it('describes a document in a few words', () => {
    const base = {
      id: 'd1',
      name: 'a.pdf',
      mime: 'application/pdf',
      hidden_chars: 0,
      created_at: '',
    }
    expect(documentMeta({ ...base, pages: 3, mine: false, status: 'extracted' })).toBe(
      '3 pages, from someone else',
    )
    expect(documentMeta({ ...base, pages: 1, mine: true, status: 'no_text' })).toBe(
      '1 page, yours, no text to read yet',
    )
    expect(
      documentMeta({ ...base, pages: 2, mine: false, status: 'extracted', hidden_chars: 121 }),
    ).toBe('2 pages, from someone else, 121 hidden characters left out')
  })
})
