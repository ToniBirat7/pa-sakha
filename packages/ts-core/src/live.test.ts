import { afterEach, describe, expect, it, vi } from 'vitest'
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

// Every voice a test made is closed after it: one left open keeps trying on real timers and
// adds its sockets to the next test's (a flake under load).
const made: LiveVoice[] = []
afterEach(() => {
  for (const voice of made.splice(0)) voice.close()
  vi.useRealTimers()
})

function live(refresh?: () => Promise<void>, more: Partial<LiveOptions> = {}) {
  FakeSocket.all = []
  const voice = new LiveVoice({
    url: 'ws://test/v1/voice/live',
    timezone: 'Asia/Kathmandu',
    open: (url) => new FakeSocket(url) as unknown as WebSocket,
    againMs: [0, 0, 0],
    ...(refresh ? { refresh } : {}),
    ...more,
  })
  made.push(voice)
  return voice
}

const waited = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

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

describe('LiveVoice and a turn refused', () => {
  it('fails the reply a refusal names, and leaves an utterance alone', async () => {
    const voice = live()
    const said = voice.begin('m30')
    await tick()
    last().accept()
    const reply = voice.say('m31', 'Plan my day', () => {})
    last().answer({ type: 'error', status: 429, id: 'm31', detail: 'Try again in a moment.' })
    await expect(reply).rejects.toMatchObject({ status: 429 })
    said.frame(pcm())
    const words = said.end(false)
    last().answer({ type: 'words', id: 'm30', text: 'Still heard', language: null })
    expect(await words).toMatchObject({ text: 'Still heard' })
    voice.close()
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

  it('lets go of a socket gone half open while words are owed, and sends them on another', async () => {
    const voice = live(undefined, { pingMs: 5, quietMs: 40 })
    const said = voice.begin('m20')
    await tick()
    const half = last()
    half.accept()
    said.frame(pcm())
    void said.end(false)
    await waited(80) // asked, and nothing came back, not even a close
    expect(half.sent).toContainEqual({ type: 'ping' })
    expect(half.readyState).toBe(3)
    const again = last()
    expect(again).not.toBe(half)
    again.accept()
    expect(again.sent.slice(1)).toEqual([
      { type: 'start', id: 'm20' },
      { frame: 0, bytes: 3200 },
      { type: 'end', frames: 1, turn: false },
    ])
    voice.close()
  })

  it('keeps a socket that answers, and asks nothing of one with nothing owed', async () => {
    const voice = live(undefined, { pingMs: 5, quietMs: 40 })
    const idle = voice.begin('m21')
    await tick()
    const socket = last()
    socket.accept()
    await waited(60)
    expect(socket.sent).not.toContainEqual({ type: 'ping' })
    idle.frame(pcm())
    void idle.end(false)
    for (let n = 0; n < 8; n += 1) {
      await waited(10)
      socket.answer({ type: 'pong' }) // a slow hearing: the server still reads and answers
    }
    expect(socket.sent).toContainEqual({ type: 'ping' })
    expect(FakeSocket.all).toEqual([socket])
    voice.close()
  })

  it('tries again when a socket opens but never says ready', async () => {
    vi.useFakeTimers() // four tries of 10 ms each: real timers under load ran past all four
    const voice = live(undefined, { openMs: 10 })
    voice.begin('m10').speaking()
    await vi.advanceTimersByTimeAsync(0)
    const silent = last()
    await vi.advanceTimersByTimeAsync(11)
    expect(FakeSocket.all).toHaveLength(2)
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

  it('after a reconnect asks for the older reply first, and keeps each reply to its turn', async () => {
    const voice = live()
    const said = voice.begin('m14')
    await tick()
    last().accept()
    said.frame(pcm())
    const words = said.end(true)
    last().answer({ type: 'words', id: 'm14', text: 'Plan my day', language: 'en' })
    await words
    const older = voice.answer('m14', 'Plan my day', () => {})
    const next = voice.begin('m15') // talked over the reply, then the socket dropped
    next.frame(pcm())
    const nextWords = next.end(true)
    last().drop()
    await tick()
    const again = last()
    again.accept()
    const kinds = again.sent.map((m) => ('type' in m ? `${m.type}:${m.id ?? ''}` : 'frame'))
    expect(kinds.slice(1)).toEqual(['say:m14', 'start:m15', 'frame', 'end:'])
    again.answer({ type: 'text', add: 'Morning: ', id: 'm14' })
    again.answer({ type: 'words', id: 'm15', text: 'No, tomorrow', language: 'en' })
    await nextWords
    const shown: string[] = []
    const newer = voice.answer('m15', 'No, tomorrow', (add) => shown.push(add))
    await expect(older).rejects.toMatchObject({ message: 'replaced' })
    again.answer({ type: 'done', turn: TURN, id: 'm14' }) // the older turn ends late
    again.answer({ type: 'text', add: 'Tomorrow, then.', id: 'm15' })
    const tomorrow = { ...TURN, reply: 'Tomorrow, then.' }
    again.answer({ type: 'done', turn: tomorrow, id: 'm15' })
    expect(await newer).toEqual(tomorrow)
    expect(shown).toEqual(['Tomorrow, then.'])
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
