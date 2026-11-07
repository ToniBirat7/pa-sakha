import type { Schemas } from './api'

/** What the Talk socket tells the device (docs/architecture/talk.md). */
export type TalkEvents = {
  /** A Live session is open: the microphone's frames are heard from now. */
  ready?: () => void
  /** The person's words so far, for the caption. */
  hearing?: (text: string) => void
  /** Sakha's brain is working on what was heard. */
  thinking?: (heard: string) => void
  /** The brain is still at it past Talk's cap, or (`queued`) the turn waits in the person's
   * task queue: the front says so and the talk goes on; the result comes as a later `turn`
   * with `late` true (docs/architecture/talk.md). */
  working?: (heard: string, queued: boolean) => void
  /** Sakha is looking something up on the web for this turn. */
  searching?: (query: string) => void
  /** One turn's voice, streamed at this path of the API (opened once, with the sign-in). */
  audio?: (path: string) => void
  /** A turn the brain answered and stored; `late` when it is the result of a `working` one. */
  turn?: (said: string, turn: Schemas['TurnOut'], late: boolean) => void
  /** An exchange the front answered itself, stored as two messages. */
  kept?: (said: string, reply: string) => void
  /** Words the device says itself; with `cloud` false only a voice on the device may. */
  read?: (text: string, cloud: boolean) => void
  /** How loud the turn's voice is, 0 to 1, at `atMs` of the voice's own time (its first
   * sound is 0): the wave follows the voice as it plays, however long the player buffered. */
  level?: (value: number, atMs: number) => void
  /** The person spoke over Sakha: stop playing. */
  interrupted?: () => void
  /** The turn is over. */
  done?: () => void
  /** The session is being opened again (Google ended it, or the connection dropped). */
  reconnecting?: () => void
  /** Closed for good: 4503 when the server has no front (talk through the Live pill instead),
   * 4402 when today's budget is spent, 0 when it could not connect again. */
  closed?: (code: number) => void
}

export type TalkOptions = {
  /** `ws://` or `wss://` address of `/v1/voice/talk`. */
  url: string
  timezone: string
  /** Opens the socket: the browser's `new WebSocket(url)`, or the phone's with its token. */
  open: (url: string) => WebSocket
  /** Called on close code 4401; the socket is opened again after it. */
  refresh?: () => Promise<void>
  /** Waits before each reopening; three tries in all. */
  againMs?: readonly number[]
}

export const NO_FRONT = 4503
const SIGN_IN_AGAIN = 4401
const AGAIN_MS = [500, 1500, 4000] as const

/** The Talk socket: the microphone in, the conversation's events out. Frames sent while it is
 * opening are dropped (Talk is live: words said into a closed socket are not wanted later). */
export class TalkVoice {
  private socket: WebSocket | null = null
  private ended = false
  private tries = 0

  constructor(
    private readonly options: TalkOptions,
    private readonly events: TalkEvents,
  ) {}

  start(): void {
    this.ended = false
    this.tries = 0
    this.connect()
  }

  /** About 100 ms of 16 kHz mono 16-bit PCM, sent as it is. */
  frame(pcm: ArrayBuffer): void {
    const socket = this.socket
    if (socket && socket.readyState === 1) socket.send(new Uint8Array(pcm))
  }

  /** The person tapped while Sakha speaks: the rest of the turn is not played. */
  stop(): void {
    const socket = this.socket
    if (socket && socket.readyState === 1) socket.send(JSON.stringify({ type: 'stop' }))
  }

  close(): void {
    this.ended = true
    const socket = this.socket
    this.socket = null
    if (socket) {
      socket.onclose = null
      socket.onmessage = null
      socket.close()
    }
  }

  private connect(): void {
    let socket: WebSocket
    try {
      socket = this.options.open(this.options.url)
    } catch {
      this.again(1006)
      return
    }
    socket.binaryType = 'arraybuffer'
    this.socket = socket
    socket.onopen = () =>
      socket.send(JSON.stringify({ type: 'hello', timezone: this.options.timezone }))
    socket.onmessage = (event) => {
      if (this.socket !== socket || typeof event.data !== 'string') return
      this.take(JSON.parse(event.data) as { type: string } & Record<string, unknown>)
    }
    socket.onclose = (event) => {
      if (this.socket !== socket) return
      this.socket = null
      void this.lost(event.code || 1006)
    }
    socket.onerror = () => {}
  }

  private take(message: { type: string } & Record<string, unknown>): void {
    const e = this.events
    switch (message.type) {
      case 'ready':
        this.tries = 0
        e.ready?.()
        break
      case 'hearing':
        e.hearing?.(String(message.text ?? ''))
        break
      case 'thinking':
        e.thinking?.(String(message.heard ?? ''))
        break
      case 'working':
        e.working?.(String(message.heard ?? ''), message.queued === true)
        break
      case 'searching':
        e.searching?.(String(message.query ?? ''))
        break
      case 'audio':
        e.audio?.(String(message.url ?? ''))
        break
      case 'turn':
        e.turn?.(
          String(message.said ?? ''),
          message.turn as Schemas['TurnOut'],
          message.late === true,
        )
        break
      case 'kept':
        e.kept?.(String(message.said ?? ''), String(message.reply ?? ''))
        break
      case 'read':
        e.read?.(String(message.text ?? ''), message.cloud === true)
        break
      case 'level':
        e.level?.(Number(message.v ?? 0), Number(message.at ?? 0))
        break
      case 'interrupted':
        e.interrupted?.()
        break
      case 'done':
        e.done?.()
        break
      case 'reconnecting':
        e.reconnecting?.()
        break
    }
  }

  private async lost(code: number): Promise<void> {
    if (this.ended) return
    if (code === SIGN_IN_AGAIN && this.options.refresh) {
      try {
        await this.options.refresh()
      } catch {
        this.finish(code)
        return
      }
    } else if (code >= 4000) {
      this.finish(code) // refused: trying again changes nothing
      return
    }
    this.again(code)
  }

  private again(code: number): void {
    const waits = this.options.againMs ?? AGAIN_MS
    const wait = waits[this.tries]
    this.tries += 1
    if (wait === undefined) {
      this.finish(code >= 4000 ? code : 0)
      return
    }
    this.events.reconnecting?.()
    setTimeout(() => {
      if (!this.ended) this.connect()
    }, wait)
  }

  private finish(code: number): void {
    this.ended = true
    this.events.closed?.(code)
  }
}
