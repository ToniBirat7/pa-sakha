import { afterEach, describe, expect, it } from 'vitest'
import type { Schemas } from './api'
import { NO_FRONT, type TalkEvents, TalkVoice } from './talk'

class FakeSocket {
  static all: FakeSocket[] = []
  readyState = 0
  binaryType = 'blob'
  sent: (Record<string, unknown> | number)[] = []
  onopen: ((event: unknown) => void) | null = null
  onmessage: ((event: { data: unknown }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  onerror: ((event: unknown) => void) | null = null

  constructor(readonly url: string) {
    FakeSocket.all.push(this)
  }

  send(data: string | Uint8Array) {
    this.sent.push(
      typeof data === 'string' ? (JSON.parse(data) as Record<string, unknown>) : data.byteLength,
    )
  }

  close() {
    this.drop(1000)
  }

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
const made: TalkVoice[] = []
afterEach(() => {
  for (const voice of made.splice(0)) voice.close()
})

function talk(events: TalkEvents, refresh?: () => Promise<void>) {
  FakeSocket.all = []
  const voice = new TalkVoice(
    {
      url: 'ws://test/v1/voice/talk',
      timezone: 'Asia/Kathmandu',
      open: (url) => new FakeSocket(url) as unknown as WebSocket,
      againMs: [0, 0],
      ...(refresh ? { refresh } : {}),
    },
    events,
  )
  made.push(voice)
  voice.start()
  return voice
}

describe('TalkVoice', () => {
  it('says hello, streams the microphone once open, and passes on what the server says', () => {
    const seen: string[] = []
    const voice = talk({
      ready: () => seen.push('ready'),
      hearing: (text) => seen.push(`hearing ${text}`),
      thinking: (heard) => seen.push(`thinking ${heard}`),
      working: (heard, queued) => seen.push(`working ${heard}${queued ? ' queued' : ''}`),
      searching: (query) => seen.push(`searching ${query}`),
      audio: (path) => seen.push(`audio ${path}`),
      turn: (said, turn, late) => seen.push(`turn ${said}: ${turn.reply}${late ? ' late' : ''}`),
      kept: (said, reply) => seen.push(`kept ${said}: ${reply}`),
      read: (text, cloud) => seen.push(`read ${text} ${cloud}`),
      level: (value, atMs) => seen.push(`level ${value} at ${atMs}`),
      interrupted: () => seen.push('interrupted'),
      done: () => seen.push('done'),
    })
    const socket = FakeSocket.all[0] as FakeSocket
    voice.frame(new ArrayBuffer(3200)) // not open yet: dropped, never sent late
    socket.accept()
    expect(socket.sent).toEqual([{ type: 'hello', timezone: 'Asia/Kathmandu' }])
    voice.frame(new ArrayBuffer(3200))
    voice.stop()
    expect(socket.sent.slice(1)).toEqual([3200, { type: 'stop' }])
    const turn = { reply: 'Start with the report.' } as Schemas['TurnOut']
    for (const message of [
      { type: 'hearing', text: 'Kasto' },
      { type: 'thinking', heard: 'What first?' },
      { type: 'working', heard: 'Remind me tomorrow' },
      { type: 'working', heard: 'And the rent', queued: true },
      { type: 'searching', query: 'Nepal news today' },
      { type: 'audio', url: '/v1/voice/talk/audio/abc' },
      { type: 'turn', said: 'What first?', turn },
      { type: 'turn', said: 'Remind me tomorrow', turn, late: true },
      { type: 'kept', said: 'Kasto chha?', reply: 'Ramro.' },
      { type: 'read', text: 'Start with the report.', cloud: false },
      { type: 'level', v: 0.42, at: 240 },
      { type: 'interrupted' },
      { type: 'done' },
    ])
      socket.answer(message)
    expect(seen).toEqual([
      'ready',
      'hearing Kasto',
      'thinking What first?',
      'working Remind me tomorrow',
      'working And the rent queued',
      'searching Nepal news today',
      'audio /v1/voice/talk/audio/abc',
      'turn What first?: Start with the report.',
      'turn Remind me tomorrow: Start with the report. late',
      'kept Kasto chha?: Ramro.',
      'read Start with the report. false',
      'level 0.42 at 240',
      'interrupted',
      'done',
    ])
  })

  it('opens again after a drop, and gives up after its tries', async () => {
    const closed: number[] = []
    let reconnecting = 0
    talk({ closed: (code) => closed.push(code), reconnecting: () => (reconnecting += 1) })
    ;(FakeSocket.all[0] as FakeSocket).accept()
    ;(FakeSocket.all[0] as FakeSocket).drop()
    await tick()
    expect(FakeSocket.all).toHaveLength(2)
    ;(FakeSocket.all[1] as FakeSocket).drop()
    await tick()
    ;(FakeSocket.all[2] as FakeSocket).drop()
    await tick()
    expect(FakeSocket.all).toHaveLength(3)
    expect(reconnecting).toBe(2)
    expect(closed).toEqual([0])
  })

  it('a refusal ends it at once, and an expired sign-in is refreshed first', async () => {
    const closed: number[] = []
    talk({ closed: (code) => closed.push(code) })
    ;(FakeSocket.all[0] as FakeSocket).drop(NO_FRONT)
    await tick()
    expect(FakeSocket.all).toHaveLength(1)
    expect(closed).toEqual([NO_FRONT])

    let refreshed = 0
    talk({}, async () => {
      refreshed += 1
    })
    ;(FakeSocket.all[0] as FakeSocket).drop(4401)
    await tick()
    await tick()
    expect(refreshed).toBe(1)
    expect(FakeSocket.all).toHaveLength(2)
  })

  it('closing it opens nothing again', async () => {
    const voice = talk({})
    ;(FakeSocket.all[0] as FakeSocket).accept()
    voice.close()
    await tick()
    expect(FakeSocket.all).toHaveLength(1)
  })
})
