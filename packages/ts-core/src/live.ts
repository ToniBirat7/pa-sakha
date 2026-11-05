import type { Schemas } from './api'

/** What one utterance was heard as, or null when nothing was. */
export type LiveWords = { text: string; language: string | null } | null

/** A refusal from the live socket, with the HTTP status the clip routes give for it (413, 415,
 * 422, 429, 503), or 0 when the connection could not be had again. */
export class LiveError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
    this.name = 'LiveError'
  }
}

export type LiveOptions = {
  /** `ws://` or `wss://` address of `/v1/voice/live`. */
  url: string
  timezone: string
  /** Opens the socket: the browser's `new WebSocket(url)` (its cookie goes with it), or the
   * phone's with its bearer token in a header. */
  open: (url: string) => WebSocket
  /** Called when the server asks to sign in again (close code 4401): the web app reads
   * `GET /v1/me`, which refreshes its cookie, before the socket is opened again. */
  refresh?: () => Promise<void>
  /** Waits before each reopening, longer each time; three tries in all. */
  againMs?: readonly number[]
  /** How long an opening may wait for `ready` before it counts as failed. */
  openMs?: number
  /** How long an ended utterance may wait for its words before the clip routes are tried. */
  wordsMs?: number
  /** How often the socket is asked whether it is there while something on it is owed. */
  pingMs?: number
  /** A socket that says nothing this long while something is owed is taken for gone. */
  quietMs?: number
}

type Reply = {
  id: string
  words: string
  onText: (add: string) => void
  onRestart: () => void
  done: (turn: Schemas['TurnOut']) => void
  fail: (error: Error) => void
}

type Spoken = {
  id: string
  frames: Uint8Array<ArrayBuffer>[]
  // Speech was heard, or the utterance ended: until then nothing of it leaves the device.
  sent: boolean
  // Where each stretch heard at a pause in a dump ends, and the last pause's frame count.
  cuts: number[]
  peeked: number
  // Speech was heard after the last peek, so the peek's words are not all of it.
  spokeSincePeek: boolean
  ended: { turn: boolean } | null
  waiting: ReturnType<typeof setTimeout> | null
  onEarly: (text: string) => void
  heard: (words: LiveWords) => void
  fail: (error: Error) => void
}

/** The `end` of an utterance; with nothing said since its last peek, the peek's frame count, so
 * the server takes the words it heard then instead of hearing it all again. */
function ending(spoken: Spoken): { type: 'end'; frames: number; turn: boolean; peeked?: number } {
  const turn = spoken.ended?.turn ?? true
  const quiet = spoken.peeked > 0 && !spoken.spokeSincePeek
  return {
    type: 'end',
    frames: spoken.frames.length,
    turn,
    ...(quiet ? { peeked: spoken.peeked } : {}),
  }
}

const SIGN_IN_AGAIN = 4401
const AGAIN_MS = [250, 1000, 3000] as const
// A socket can open and then hear nothing, or a connection go half open on a change of
// network with no close; without these the turn waited on it for ever.
const OPEN_MS = 10_000
const WORDS_MS = 30_000 // hearing may take Gemini's 12 s and Whisper's after it
// A socket gone half open (a change of network) closes nothing: asked every 4 s while words or
// a reply are owed, one silent for 10 s is opened again and sent what is owed, well before the
// words' 30 s. The server reads the socket while it hears, so a slow hearing still answers.
const PING_MS = 4_000
const QUIET_MS = 10_000
/** The longest utterance the socket takes: five minutes, against a clip's 55 s, since a dump
 * is heard a stretch at a time while it is said. */
export const LIVE_LONGEST_MS = 300_000
/** A pause this many frames (20 s) after the last stretch ends one: the server hears it at
 * once, whatever is said after it (`STRETCH_FRAMES` in the live route). */
export const STRETCH_FRAMES = 200

/** Whether a reply's event belongs to the turn `id`; a server before 2026-11-04 named none. */
function ours(message: Record<string, unknown>, id: string): boolean {
  return message.id === undefined || message.id === id
}

function framed(n: number, pcm: ArrayBuffer): Uint8Array<ArrayBuffer> {
  const out = new Uint8Array(4 + pcm.byteLength)
  new DataView(out.buffer).setUint32(0, n, false)
  out.set(new Uint8Array(pcm), 4)
  return out
}

/** One live voice socket (docs/architecture/live-voice.md): the microphone sent as it is said,
 * the words back, and the reply as it is written. An utterance's frames are kept until its
 * words come back, so a socket that drops is opened again and sent everything once more under
 * the same message id; a reply cut off is asked for again with the same words and id, which
 * the server answers once. */
export class LiveVoice {
  private socket: WebSocket | null = null
  private connecting: WebSocket | null = null
  private opening: Promise<void> | null = null
  private spoken: Spoken | null = null
  private reply: Reply | null = null
  // A reply's events that came before `answer` was asked: the turn starts on the server as
  // soon as the words are sent, and its first text can arrive before the page asks for it.
  private unclaimed: ({ type: string } & Record<string, unknown>)[] = []
  private closed = false
  private heardAt = 0
  private beat: ReturnType<typeof setInterval> | null = null

  constructor(private readonly options: LiveOptions) {}

  /** A new utterance under the message id `id`; it replaces one not yet ended. Its frames are
   * kept on the device until `speaking` (or `end`), so a listen that hears nobody sends nothing;
   * the socket is opened meanwhile, ready for the first word. Its words come from `end`;
   * `onEarly` gets the words of each `peek`. */
  begin(id: string, onEarly: (text: string) => void = () => {}) {
    this.spoken?.fail(new LiveError(0, 'replaced'))
    this.unclaimed = []
    let heard: (words: LiveWords) => void = () => {}
    let fail: (error: Error) => void = () => {}
    const words = new Promise<LiveWords>((resolve, reject) => {
      heard = resolve
      fail = reject
    })
    words.catch(() => {}) // an utterance dropped before its end is not an error to anyone
    const spoken: Spoken = {
      id,
      frames: [],
      sent: false,
      cuts: [],
      peeked: 0,
      spokeSincePeek: false,
      ended: null,
      waiting: null,
      onEarly,
      heard,
      fail,
    }
    this.spoken = spoken
    if (!this.socket) void this.connect()
    const mine = () => this.spoken === spoken
    const send = () => {
      if (spoken.sent) return
      spoken.sent = true
      this.sendText({ type: 'start', id })
      for (const data of spoken.frames) this.sendData(data)
    }
    const peek = (onlyStretch: boolean) => {
      if (!mine() || spoken.ended || spoken.frames.length === 0) return
      const n = spoken.frames.length
      const stretch = n - (spoken.cuts.at(-1) ?? 0) >= STRETCH_FRAMES
      if (onlyStretch && !stretch) return
      send()
      if (stretch) spoken.cuts.push(n)
      else {
        spoken.peeked = n
        spoken.spokeSincePeek = false
      }
      this.sendText({ type: 'peek', frames: n })
    }
    return {
      /** About 100 ms of 16 kHz mono 16-bit PCM. */
      frame: (pcm: ArrayBuffer) => {
        if (!mine() || spoken.ended) return
        const data = framed(spoken.frames.length, pcm)
        spoken.frames.push(data)
        if (spoken.sent) this.sendData(data)
      },
      /** Speech was heard (at its start, and again after each pause): what was kept is sent,
       * and each frame from here as it comes. */
      speaking: () => {
        if (!mine() || spoken.ended) return
        send()
        spoken.spokeSincePeek = true
      },
      /** At a pause: hear what was said so far while the silence is waited out. */
      peek: () => peek(false),
      /** At a pause in a dump: what was said since the last stretch is heard now if it is a
       * stretch of `STRETCH_FRAMES`, so the end waits only on what came after it. */
      pause: () => peek(true),
      /** The utterance is over: its words, and with `turn` a chat turn on them at once; with
       * no frames at all, a `LiveError` of status 0, as when the socket cannot be had. */
      end: (turn: boolean): Promise<LiveWords> => {
        if (mine() && !spoken.ended) {
          spoken.ended = { turn }
          if (spoken.frames.length === 0) {
            // Nothing came to stream (the web's worklet would not load, say): the socket cannot
            // hear it, but a clip recorded beside it can, so the clip routes are tried.
            this.spoken = null
            fail(new LiveError(0, 'Nothing was streamed.'))
          } else {
            send()
            this.sendText(ending(spoken))
            spoken.waiting = setTimeout(() => {
              if (!mine()) return
              this.spoken = null
              fail(new LiveError(0, 'Voice took too long. Check the connection and try again.'))
            }, this.options.wordsMs ?? WORDS_MS)
          }
        }
        return words
      },
      /** Drops the utterance unheard. */
      cancel: () => {
        if (mine()) this.spoken = null
      },
    }
  }

  /** The reply to the turn that `end(true)` started for `id` on `words`, or to `say`. */
  answer(
    id: string,
    words: string,
    onText: (add: string) => void,
    onRestart: () => void = () => {},
  ): Promise<Schemas['TurnOut']> {
    this.reply?.fail(new LiveError(0, 'replaced'))
    const reply = new Promise<Schemas['TurnOut']>((done, fail) => {
      this.reply = { id, words, onText, onRestart, done, fail }
    })
    const waiting = this.unclaimed
    this.unclaimed = []
    for (const message of waiting) if (ours(message, id)) this.take(message)
    return reply
  }

  /** A chat turn on words typed, or heard words that chose nothing on a card. */
  say(
    id: string,
    text: string,
    onText: (add: string) => void,
    onRestart?: () => void,
  ): Promise<Schemas['TurnOut']> {
    this.unclaimed = []
    const reply = this.answer(id, text, onText, onRestart)
    this.sendText({ type: 'say', id, text })
    return reply
  }

  /** Ends the socket for good. A caller still waiting on words or a reply is left waiting: the
   * page that asked is going, and a rejection would send its clip by the other routes. */
  close(): void {
    this.closed = true
    this.stopBeat()
    if (this.spoken?.waiting) clearTimeout(this.spoken.waiting)
    this.socket?.close()
    this.connecting?.close() // still opening: it would outlive the page that wanted it
    this.socket = null
    this.connecting = null
    this.spoken = null
    this.reply = null
  }

  private sendText(message: Record<string, unknown>): void {
    const socket = this.socket
    if (socket && socket.readyState === 1) socket.send(JSON.stringify(message))
    else void this.connect()
  }

  private sendData(data: Uint8Array<ArrayBuffer>): void {
    const socket = this.socket
    if (socket && socket.readyState === 1) socket.send(data)
    else void this.connect()
  }

  /** Opens the socket, or waits for the opening under way. After it opens, what is owed is
   * sent again: the utterance with every frame, its peek and its end, or the reply's words. */
  private connect(): Promise<void> {
    if (this.closed) return Promise.resolve()
    if (!this.opening) {
      const opening: Promise<void> = this.reopen().finally(() => {
        if (this.opening === opening) this.opening = null
      })
      this.opening = opening
    }
    return this.opening
  }

  private async reopen(): Promise<void> {
    const waits = this.options.againMs ?? AGAIN_MS
    for (let attempt = 0; attempt <= waits.length; attempt += 1) {
      if (this.closed) return
      const code = await this.once()
      if (code === null) return
      if (code === SIGN_IN_AGAIN && this.options.refresh) {
        try {
          await this.options.refresh()
        } catch {
          break
        }
      } else if (code >= 4000) break // refused: trying again changes nothing
      const wait = waits[attempt]
      if (wait === undefined) break
      await new Promise((resolve) => setTimeout(resolve, wait))
    }
    this.give(new LiveError(0, 'Voice could not connect. Check the connection and try again.'))
  }

  /** One attempt: null once `ready` came, else the close code. */
  private once(): Promise<number | null> {
    return new Promise((settle) => {
      let socket: WebSocket
      try {
        socket = this.options.open(this.options.url)
      } catch {
        settle(1006)
        return
      }
      socket.binaryType = 'arraybuffer'
      this.connecting = socket
      let ready = false
      const late = setTimeout(() => {
        if (ready) return
        // Settled here: a `ready` or a close after this belongs to no attempt.
        if (this.connecting === socket) this.connecting = null
        socket.onmessage = null
        socket.onclose = null
        socket.close()
        settle(1006)
      }, this.options.openMs ?? OPEN_MS)
      socket.onopen = () =>
        socket.send(JSON.stringify({ type: 'hello', timezone: this.options.timezone }))
      socket.onmessage = (event) => {
        if (typeof event.data !== 'string') return
        const message = JSON.parse(event.data) as { type: string } & Record<string, unknown>
        if (!ready) {
          if (message.type === 'ready') {
            ready = true
            clearTimeout(late)
            if (this.connecting === socket) this.connecting = null
            if (this.closed) {
              socket.close()
              settle(null)
              return
            }
            this.socket = socket
            this.opening = null // a drop from here on opens again
            this.listenFor(socket)
            this.resend() // before anything else can be sent on it
            settle(null)
          }
          return
        }
        this.heardAt = Date.now()
        this.take(message)
      }
      socket.onclose = (event) => {
        if (!ready) {
          clearTimeout(late)
          if (this.connecting === socket) this.connecting = null
          settle(event.code || 1006)
          return
        }
        this.lost(socket)
      }
      socket.onerror = () => {}
    })
  }

  /** A socket that is no more: open again and send what is owed. A socket already replaced
   * closing late owes nothing; opening again for it would leave two sockets feeding one reply. */
  private lost(socket: WebSocket): void {
    if (this.socket !== socket) return
    this.socket = null
    this.stopBeat()
    if (!this.closed && (this.spoken || this.reply)) void this.connect()
  }

  /** While words or a reply are owed, asks the open socket whether it is there; one that has
   * said nothing for `quietMs` is let go and another opened. Nothing is asked while idle. */
  private listenFor(socket: WebSocket): void {
    this.stopBeat()
    this.heardAt = Date.now()
    const quietMs = this.options.quietMs ?? QUIET_MS
    this.beat = setInterval(() => {
      if (this.socket !== socket) return
      const owed = Boolean(this.spoken?.sent || this.reply)
      if (!owed) {
        this.heardAt = Date.now()
        return
      }
      if (Date.now() - this.heardAt < quietMs) {
        this.sendText({ type: 'ping' })
        return
      }
      socket.onmessage = null
      socket.onclose = null
      this.lost(socket)
      socket.close()
    }, this.options.pingMs ?? PING_MS)
  }

  private stopBeat(): void {
    if (this.beat) clearInterval(this.beat)
    this.beat = null
  }

  private resend(): void {
    // A reply can still be owed while a new utterance is open (a tap to talk while Sakha
    // speaks): it is asked for as well, or its turn would never be heard from again. It goes
    // first, so the turn of the newer utterance, started when its words are heard, is the
    // one the server sends last.
    if (this.reply) {
      // The words came back and the turn started: the same words under the same id get the
      // reply that turn stores, and start no second one.
      this.reply.onRestart()
      this.sendText({ type: 'say', id: this.reply.id, text: this.reply.words })
    }
    const spoken = this.spoken
    if (spoken?.sent) {
      this.sendText({ type: 'start', id: spoken.id })
      for (const data of spoken.frames) this.sendData(data)
      for (const n of spoken.cuts) this.sendText({ type: 'peek', frames: n })
      if (spoken.peeked > (spoken.cuts.at(-1) ?? 0) && !spoken.ended)
        this.sendText({ type: 'peek', frames: spoken.peeked })
      if (spoken.ended) this.sendText(ending(spoken))
    }
  }

  private give(error: Error): void {
    if (this.spoken?.waiting) clearTimeout(this.spoken.waiting)
    this.spoken?.fail(error)
    this.reply?.fail(error)
    this.spoken = null
    this.reply = null
  }

  private take(message: { type: string } & Record<string, unknown>): void {
    const spoken = this.spoken
    const reply = this.reply
    switch (message.type) {
      case 'missing':
        if (!spoken?.ended) return
        for (const n of message.frames as number[]) {
          const data = spoken.frames[n]
          if (data) this.sendData(data)
        }
        this.sendText(ending(spoken))
        return
      case 'early':
        if (spoken && message.id === spoken.id) spoken.onEarly(String(message.text))
        return
      case 'words':
      case 'unheard':
        if (!spoken || message.id !== spoken.id) return
        this.spoken = null
        if (spoken.waiting) clearTimeout(spoken.waiting)
        spoken.heard(
          message.type === 'words'
            ? { text: String(message.text), language: (message.language as string | null) ?? null }
            : null,
        )
        return
      case 'error':
        // A turn refused (too many at once) names its message id; nothing of it was stored.
        if (reply && message.id !== undefined && message.id === reply.id) {
          this.reply = null
          reply.fail(new LiveError(Number(message.status), String(message.detail)))
          return
        }
        if (spoken?.ended) {
          this.spoken = null
          if (spoken.waiting) clearTimeout(spoken.waiting)
          spoken.fail(new LiveError(Number(message.status), String(message.detail)))
        }
        return
      case 'text':
      case 'restart':
      case 'done':
      case 'failed':
        if (!reply) {
          this.unclaimed.push(message)
          return
        }
        if (!ours(message, reply.id)) return // an older turn still sending after a reconnect
    }
    switch (message.type) {
      case 'text':
        reply?.onText(String(message.add))
        return
      case 'restart':
        reply?.onRestart()
        return
      case 'done':
        if (!reply) return
        this.reply = null
        reply.done(message.turn as Schemas['TurnOut'])
        return
      case 'failed':
        if (!reply) return
        this.reply = null
        reply.fail(new LiveError(0, 'Sakha has not answered yet. The answer will appear in Chat.'))
        return
    }
  }
}
