import { describe, expect, it, vi } from 'vitest'
import type { Schemas } from './api'
import { LiveError, type LiveOptions, LiveVoice, STRETCH_FRAMES } from './live'

type Sent = Record<string, unknown> | { frame: number; bytes: number }

class FakeSocket {
  static all: FakeSocket[] = []
  readyState = 0
  binaryType = 'blob'
  sent: Sent[] = []
  onopen: ((event: unknown) => void) | null = null
  onmessage: ((event: { data: unknown }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  onerror: ((event: unknown) => void) | null = null

  constructor(readonly url: string) {
    FakeSocket.all.push(this)
  }

  send(data: string | Uint8Array) {
    this.sent.push(
      typeof data === 'string'
        ? (JSON.parse(data) as Record<string, unknown>)
        : { frame: new DataView(data.buffer).getUint32(0), bytes: data.byteLength - 4 },
    )
  }

  close() {
    this.drop(1000)
  }

  /** The server's side. */
  accept() {
    this.readyState = 1
    this.onopen?.({})
    this.answer({ type: 'ready' })
  }

  answer(message: Record<string, unknown>) {
    this.onmessage?.({ data: JSON.stringify(message) })
  }

  drop(code = 1006) {
    this.readyState = 3
    this.onclose?.({ code })
  }
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 0))
const pcm = () => new ArrayBuffer(3200)
const TURN = { reply: 'Start with the report.', held: false } as Schemas['TurnOut']

function live(refresh?: () => Promise<void>, more: Partial<LiveOptions> = {}) {
  FakeSocket.all = []
  return new LiveVoice({
    url: 'ws://test/v1/voice/live',
    timezone: 'Asia/Kathmandu',
    open: (url) => new FakeSocket(url) as unknown as WebSocket,
    againMs: [0, 0, 0],
    ...(refresh ? { refresh } : {}),
    ...more,
  })
}

const after = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

const last = () => FakeSocket.all.at(-1) as FakeSocket

describe('LiveVoice', () => {
  it('sends numbered frames, gets the words, and the reply written before it was asked for', async () => {
    const voice = live()
    const said = voice.begin('m1')
    await tick()
    last().accept()
    said.frame(pcm())
    said.frame(pcm())
    const words = said.end(true)
    const socket = last()
    expect(socket.sent).toEqual([
      { type: 'hello', timezone: 'Asia/Kathmandu' },
      { type: 'start', id: 'm1' },
      { frame: 0, bytes: 3200 },
      { frame: 1, bytes: 3200 },
      { type: 'end', frames: 2, turn: true },
    ])
    socket.answer({ type: 'words', id: 'm1', text: 'What first?', language: 'english' })
    socket.answer({ type: 'text', add: 'Start with ' }) // before `answer` is asked
    expect(await words).toEqual({ text: 'What first?', language: 'english' })
    const shown: string[] = []
    const reply = voice.answer('m1', 'What first?', (add) => shown.push(add))
    socket.answer({ type: 'text', add: 'the report.' })
    socket.answer({ type: 'done', turn: TURN })
    expect(await reply).toEqual(TURN)
    expect(shown).toEqual(['Start with ', 'the report.'])
  })

  it('opens again after a drop and sends the whole utterance under the same id', async () => {
    const voice = live()
    const said = voice.begin('m2')
    await tick()
    last().accept()
    said.frame(pcm())
    last().drop()
    said.frame(pcm()) // said while the socket was down: kept
    const words = said.end(false)
    await tick()
    const again = last()
    expect(FakeSocket.all).toHaveLength(2)
    again.accept()
    expect(again.sent).toEqual([
      { type: 'hello', timezone: 'Asia/Kathmandu' },
      { type: 'start', id: 'm2' },
      { frame: 0, bytes: 3200 },
      { frame: 1, bytes: 3200 },
      { type: 'end', frames: 2, turn: false },
    ])
    again.answer({ type: 'missing', frames: [1] })
    expect(again.sent.slice(-2)).toEqual([
      { frame: 1, bytes: 3200 },
      { type: 'end', frames: 2, turn: false },
    ])
    again.answer({ type: 'unheard', id: 'm2' })
    expect(await words).toBeNull()
  })

  it('asks again for a reply cut off after its words, with the same words and id', async () => {
    const voice = live()
    const said = voice.begin('m3')
    await tick()
    last().accept()
    said.frame(pcm())
    const words = said.end(true)
    last().answer({ type: 'words', id: 'm3', text: 'Pay rent', language: null })
    await words
    const restarted = vi.fn()
    const reply = voice.answer('m3', 'Pay rent', () => {}, restarted)
    last().drop()
    await tick()
    last().accept()
    expect(restarted).toHaveBeenCalled()
    expect(last().sent.at(-1)).toEqual({ type: 'say', id: 'm3', text: 'Pay rent' })
    last().answer({ type: 'done', turn: TURN })
    expect(await reply).toEqual(TURN)
  })

  it('signs in again on 4401, and gives up on a refusal', async () => {
    const refresh = vi.fn(async () => {})
    const voice = live(refresh)
    const said = voice.begin('m4')
    await tick()
    last().drop(4401)
    await tick()
    await tick()
    expect(refresh).toHaveBeenCalledTimes(1)
    last().accept()
    said.speaking()
    said.frame(pcm())
    expect(last().sent.at(-1)).toEqual({ frame: 0, bytes: 3200 })

    const refused = live()
    const words = refused.begin('m5').end(true)
    // Nothing was streamed in it: the clip routes are tried, as for a socket not had.
    await expect(words).rejects.toMatchObject({ status: 0 })
    const other = refused.begin('m6')
    other.frame(pcm())
    const ended = other.end(true)
    await tick()
    last().drop(4403)
    await expect(ended).rejects.toBeInstanceOf(LiveError)
    expect(FakeSocket.all).toHaveLength(1) // no second try
  })

  it('a refusal of the utterance reaches the page with its status', async () => {
    const voice = live()
    const said = voice.begin('m7')
    await tick()
    last().accept()
    said.frame(pcm())
    const words = said.end(true)
    last().answer({ type: 'error', status: 429, detail: "today's limit is reached" })
    await expect(words).rejects.toMatchObject({ status: 429 })
  })
})

describe('LiveVoice before speech', () => {
  it('opens the socket but sends nothing of a listen that hears nobody', async () => {
    const voice = live()
    const said = voice.begin('m14')
    await tick()
    last().accept()
    said.frame(pcm())
    said.frame(pcm())
    said.cancel()
    expect(last().sent).toEqual([{ type: 'hello', timezone: 'Asia/Kathmandu' }])
  })

  it('sends what was kept once speech is heard, then each frame as it comes', async () => {
    const voice = live()
    const said = voice.begin('m15')
    await tick()
    last().accept()
    said.frame(pcm())
    said.speaking()
    said.speaking()
    said.frame(pcm())
    expect(last().sent).toEqual([
      { type: 'hello', timezone: 'Asia/Kathmandu' },
      { type: 'start', id: 'm15' },
      { frame: 0, bytes: 3200 },
      { frame: 1, bytes: 3200 },
    ])
  })
})

describe('LiveVoice close', () => {
  it('closes a socket still opening, so none outlives the page', async () => {
    const voice = live()
    voice.begin('m8')
    await tick()
    const opening = last()
    voice.close()
    expect(opening.readyState).toBe(3)
  })
})

describe('LiveVoice on a connection that goes quiet', () => {
  it('gives up on words that never come, so the clip routes can be tried', async () => {
    const voice = live(undefined, { wordsMs: 20 })
    const said = voice.begin('m9')
    await tick()
    last().accept()
    said.frame(pcm())
    const words = said.end(true)
    await expect(words).rejects.toMatchObject({ status: 0 })
  })

  it('tries again when a socket opens but never says ready', async () => {
    const voice = live(undefined, { openMs: 10 })
    voice.begin('m10').speaking()
    await tick()
    const silent = last()
    await after(30)
    expect(FakeSocket.all.length).toBeGreaterThan(1)
    expect(silent.readyState).toBe(3)
    last().accept()
    expect(last().sent).toContainEqual({ type: 'start', id: 'm10' })
  })

  it('a socket already replaced closing late opens nothing more', async () => {
    const voice = live()
    const said = voice.begin('m11')
    await tick()
    const first = last()
    first.accept()
    first.readyState = 2 // closing, its close not yet come
    said.speaking()
    said.frame(pcm())
    await tick()
    const second = last()
    expect(second).not.toBe(first)
    second.accept()
    first.drop()
    await tick()
    expect(FakeSocket.all).toHaveLength(2)
  })

  it('asks again for a reply still owed when a new utterance is open', async () => {
    const voice = live()
    const said = voice.begin('m12')
    await tick()
    last().accept()
    said.frame(pcm())
    const words = said.end(true)
    last().answer({ type: 'words', id: 'm12', text: 'Plan my day', language: 'en' })
    expect(await words).toMatchObject({ text: 'Plan my day' })
    const reply = voice.answer('m12', 'Plan my day', () => {})
    const next = voice.begin('m13') // a tap to talk while the reply is still coming
    next.frame(pcm())
    next.speaking()
    last().drop()
    await tick()
    last().accept()
    expect(last().sent).toContainEqual({ type: 'start', id: 'm13' })
    expect(last().sent).toContainEqual({ type: 'say', id: 'm12', text: 'Plan my day' })
    last().answer({ type: 'done', turn: TURN })
    expect(await reply).toEqual(TURN)
  })
})

describe('LiveVoice in a long dump', () => {
  it('cuts a stretch at a pause once it is long, and sends the cuts again after a drop', async () => {
    const voice = live()
    const said = voice.begin('m9')
    await tick()
    last().accept()
    said.speaking()
    const peeks = () => last().sent.filter((m) => 'type' in m && m.type === 'peek')
    for (let n = 0; n < 50; n++) said.frame(pcm())
    said.pause() // a pause 5 s in: too short to be a stretch, so nothing is asked for
    expect(peeks()).toEqual([])
    for (let n = 50; n < STRETCH_FRAMES + 20; n++) said.frame(pcm())
    said.pause()
    said.pause() // the same pause again: under a stretch since the cut
    expect(peeks()).toEqual([{ type: 'peek', frames: STRETCH_FRAMES + 20 }])
    for (let n = 0; n < 10; n++) said.frame(pcm())
    said.peek() // a short pause after the cut is a head start, as before
    last().drop()
    await tick()
    last().accept()
    const again = last().sent
    expect(again.filter((m) => 'type' in m)).toEqual([
      { type: 'hello', timezone: 'Asia/Kathmandu' },
      { type: 'start', id: 'm9' },
      { type: 'peek', frames: STRETCH_FRAMES + 20 },
      { type: 'peek', frames: STRETCH_FRAMES + 30 },
    ])
    expect(again.filter((m) => 'frame' in m)).toHaveLength(STRETCH_FRAMES + 30)
  })
})

describe('LiveVoice and the peek at a pause', () => {
  it('ends with the peek when nothing was said after it, and without it when something was', async () => {
    const voice = live()
    const ends = () => last().sent.filter((m) => 'type' in m && m.type === 'end')
    const quiet = voice.begin('p1')
    await tick()
    last().accept()
    quiet.speaking()
    for (let n = 0; n < 12; n++) quiet.frame(pcm())
    quiet.peek()
    for (let n = 0; n < 8; n++) quiet.frame(pcm()) // the silence that ends it is streamed too
    void quiet.end(true)
    expect(ends()).toEqual([{ type: 'end', frames: 20, turn: true, peeked: 12 }])

    const more = voice.begin('p2')
    more.speaking()
    for (let n = 0; n < 12; n++) more.frame(pcm())
    more.peek()
    more.speaking() // talked again after the pause: the peek is not all of it
    for (let n = 0; n < 8; n++) more.frame(pcm())
    void more.end(true)
    expect(ends().at(-1)).toEqual({ type: 'end', frames: 20, turn: true })
  })
})
