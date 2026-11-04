// For tests only: the live voice socket's server side by hand, and the microphone stream that
// jest.setup.ts puts in place of expo-audio's.
import { LiveVoice } from '@pa-sakha/ts-core'
import * as ExpoAudio from 'expo-audio'

type Message = { type: string } & Record<string, unknown>
/** What the phone sent: a JSON message, or a frame's number and its audio. */
export type Sent = Message | { frame: number; pcm: Uint8Array }

export class LiveSocket {
  static all: LiveSocket[] = []
  readyState = 0
  binaryType = 'blob'
  sent: Sent[] = []
  onopen: (() => void) | null = null
  onmessage: ((event: { data: unknown }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  onerror: (() => void) | null = null

  constructor(readonly url: string) {
    LiveSocket.all.push(this)
  }

  send(data: string | Uint8Array) {
    // The socket's heartbeat is answered as the server does, and kept out of what was sent.
    if (typeof data === 'string' && (JSON.parse(data) as Message).type === 'ping') {
      queueMicrotask(() => this.answer({ type: 'pong' }))
      return
    }
    this.sent.push(
      typeof data === 'string'
        ? (JSON.parse(data) as Message)
        : {
            frame: new DataView(data.buffer, data.byteOffset).getUint32(0, false),
            pcm: data.slice(4),
          },
    )
  }

  close() {
    this.drop(1000)
  }

  accept() {
    this.readyState = 1
    this.onopen?.()
    this.answer({ type: 'ready' })
  }

  answer(message: Message) {
    this.onmessage?.({ data: JSON.stringify(message) })
  }

  drop(code = 1006) {
    this.readyState = 3
    this.onclose?.({ code })
  }

  messages(): Message[] {
    return this.sent.filter((s): s is Message => 'type' in s)
  }

  frames(): { frame: number; pcm: Uint8Array }[] {
    return this.sent.filter((s): s is { frame: number; pcm: Uint8Array } => 'frame' in s)
  }
}

/** A live voice client whose sockets are `LiveSocket`s, or what `open` makes. */
export function liveVoice(open?: (url: string) => WebSocket): LiveVoice {
  LiveSocket.all = []
  return new LiveVoice({
    url: 'ws://test/v1/voice/live',
    timezone: 'Asia/Kathmandu',
    open: open ?? ((url) => new LiveSocket(url) as unknown as WebSocket),
    againMs: [0, 0, 0],
  })
}

type MockStream = {
  mockOptions: { sampleRate: number; channels: number; encoding: string; audioSource?: string }
  push: (buffer: { data: ArrayBuffer; sampleRate: number; channels: number }) => void
}

/** Every microphone stream opened since the last `micStreams().length = 0`. */
export function micStreams(): MockStream[] {
  return (ExpoAudio.AudioModule.AudioStream as unknown as { all: MockStream[] }).all
}

/** `n` loud samples (well above the speech threshold) as 16-bit little-endian PCM, each one
 * different so a lost or doubled sample shows. */
export function speech(n: number): { samples: number[]; data: ArrayBuffer } {
  const samples = Array.from({ length: n }, (_, i) => (i % 2 ? 1 : -1) * (12_000 + (i % 4000)))
  const view = new DataView(new ArrayBuffer(n * 2))
  samples.forEach((s, i) => {
    view.setInt16(i * 2, s, true)
  })
  return { samples, data: view.buffer }
}
