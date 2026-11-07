import { NO_FRONT, type TalkEvents, TalkVoice } from '@pa-sakha/ts-core'
import { act, fireEvent, render, screen } from '@testing-library/react-native'
import * as ExpoAudio from 'expo-audio'
import { ThemeProvider } from '../theme'
import { TalkPill, type TalkSession } from './TalkPill'
import { micStreams, speech } from './testing'

class Socket {
  static all: Socket[] = []
  readyState = 0
  binaryType = 'blob'
  texts: Record<string, unknown>[] = []
  frames: Uint8Array[] = []
  onopen: (() => void) | null = null
  onmessage: ((event: { data: unknown }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  onerror: (() => void) | null = null

  constructor(readonly url: string) {
    Socket.all.push(this)
  }

  send(data: string | Uint8Array) {
    if (typeof data === 'string') this.texts.push(JSON.parse(data) as Record<string, unknown>)
    else this.frames.push(data)
  }

  close() {
    this.readyState = 3
  }

  accept() {
    this.readyState = 1
    this.onopen?.()
    this.answer({ type: 'ready' })
  }

  answer(message: Record<string, unknown>) {
    this.onmessage?.({ data: JSON.stringify(message) })
  }

  drop(code: number) {
    this.readyState = 3
    this.onclose?.({ code })
  }
}

function talkSession(): TalkSession {
  Socket.all = []
  return {
    talk: async (events: TalkEvents) =>
      new TalkVoice(
        {
          url: 'ws://test/v1/voice/talk',
          timezone: 'Asia/Kathmandu',
          open: (url) => new Socket(url) as unknown as WebSocket,
          againMs: [],
        },
        events,
      ),
    talkAudio: (path) => ({
      uri: `https://api.test${path}`,
      headers: { Authorization: 'Bearer t' },
    }),
  }
}

type Props = Partial<Parameters<typeof TalkPill>[0]>

async function opened(props: Props = {}) {
  micStreams().length = 0
  const session = props.session ?? talkSession()
  render(
    <ThemeProvider>
      <TalkPill
        session={session}
        speakText={() => null}
        onChanged={() => {}}
        onUnavailable={() => {}}
        onEnd={() => {}}
        {...props}
      />
    </ThemeProvider>,
  )
  await act(async () => {})
  const socket = Socket.all[0] as Socket
  await act(async () => socket.accept())
  return socket
}

const said = () => speech(3200).data // 200 ms of loud speech: a frame at least
const zeros = (bytes: Uint8Array) => bytes.every((b) => b === 0)

describe('TalkPill', () => {
  it('streams the echo-cancelled microphone and says what to do, with nothing to send', async () => {
    const socket = await opened()
    expect(socket.texts).toEqual([{ type: 'hello', timezone: 'Asia/Kathmandu' }])
    const mic = micStreams()[0]
    expect(mic?.mockOptions.audioSource).toBe('voice_communication')
    await act(async () => mic?.push({ data: said(), sampleRate: 16000, channels: 1 }))
    expect(socket.frames.length).toBeGreaterThan(0)
    expect(zeros(socket.frames[0] as Uint8Array)).toBe(false)
    expect(screen.getByTestId('talk-state')).toHaveTextContent(
      'Listening. Just talk; Sakha answers when you stop.',
    )
    expect(screen.queryByRole('button', { name: 'Send' })).toBeNull()
    await act(async () => socket.answer({ type: 'hearing', text: 'Bholi Sita lai' }))
    expect(screen.getByTestId('talk-state')).toHaveTextContent('Bholi Sita lai')
    await act(async () => socket.answer({ type: 'thinking', heard: 'Bholi Sita lai phone' }))
    expect(screen.getByTestId('talk-state')).toHaveTextContent(/Sakha is working on it/)
    await act(async () => socket.answer({ type: 'searching', query: 'Nepal news today' }))
    expect(screen.getByTestId('talk-state')).toHaveTextContent(/Looking it up on the web/)
  })

  it('plays each turn with the sign-in, hears silence meanwhile, and a tap stops it', async () => {
    const changed = jest.fn()
    const socket = await opened({ onChanged: changed })
    const create = jest.mocked(ExpoAudio.createAudioPlayer)
    create.mockClear()
    // A turn's voice that is still playing when the person taps.
    create.mockImplementationOnce((() => ({
      play: jest.fn(),
      pause: jest.fn(),
      release: jest.fn(),
      remove: jest.fn(),
      addListener: jest.fn(() => ({ remove: jest.fn() })),
    })) as never)
    await act(async () => socket.answer({ type: 'audio', url: '/v1/voice/talk/audio/abc' }))
    expect(create).toHaveBeenCalledWith({
      uri: 'https://api.test/v1/voice/talk/audio/abc',
      headers: { Authorization: 'Bearer t' },
    })
    expect(screen.getByTestId('talk-state')).toHaveTextContent(
      'Sakha is speaking. Stop to talk over it.',
    )
    // Sakha's own voice is never sent as the person's.
    await act(async () => micStreams()[0]?.push({ data: said(), sampleRate: 16000, channels: 1 }))
    expect(socket.frames.length).toBeGreaterThan(0)
    expect(socket.frames.every(zeros)).toBe(true)
    fireEvent.press(screen.getByRole('button', { name: 'Stop' }))
    expect(socket.texts.at(-1)).toEqual({ type: 'stop' })
    expect(screen.getByTestId('talk-state')).toHaveTextContent(/^Listening\./)
    await act(async () => socket.answer({ type: 'kept', said: 'Kasto chha?', reply: 'Ramro.' }))
    expect(changed).toHaveBeenCalledTimes(1)
  })

  it('hears the person again when a turn ends and the player never says it finished', async () => {
    // A turn's stream is a WAV with no length, so Android's player may stop at its end
    // without saying so (the founder's first Talk on the beta, 2026-11-07).
    jest.useFakeTimers()
    try {
      const socket = await opened()
      const create = jest.mocked(ExpoAudio.createAudioPlayer)
      const player = {
        play: jest.fn(),
        playing: true,
        currentTime: 0,
        release: jest.fn(),
        remove: jest.fn(),
        addListener: jest.fn(() => ({ remove: jest.fn() })),
      }
      create.mockImplementationOnce((() => player) as never)
      await act(async () => socket.answer({ type: 'audio', url: '/v1/voice/talk/audio/abc' }))
      await act(async () => socket.answer({ type: 'done' }))
      // Still playing after the server's turn is over: it is let finish.
      for (const at of [0.4, 0.8, 1.2, 1.6]) {
        player.currentTime = at
        await act(async () => jest.advanceTimersByTime(250))
      }
      expect(screen.getByTestId('talk-state')).toHaveTextContent(
        'Sakha is speaking. Stop to talk over it.',
      )
      expect(player.release).not.toHaveBeenCalled()
      // It reached the end and went still.
      player.playing = false
      await act(async () => jest.advanceTimersByTime(1250))
      expect(player.release).not.toHaveBeenCalled() // a slow tail is waited for
      await act(async () => jest.advanceTimersByTime(500))
      expect(player.release).toHaveBeenCalledTimes(1)
      expect(screen.getByTestId('talk-state')).toHaveTextContent(/^Listening\./)
      socket.frames.length = 0
      await act(async () => micStreams()[0]?.push({ data: said(), sampleRate: 16000, channels: 1 }))
      expect(socket.frames.length).toBeGreaterThan(0)
      expect(zeros(socket.frames[0] as Uint8Array)).toBe(false)
      expect(socket.texts.some((t) => t.type === 'stop')).toBe(false)
    } finally {
      jest.useRealTimers()
    }
  })

  it('a tap while it listens mutes it, and nothing is sent until the next', async () => {
    const socket = await opened()
    fireEvent.press(screen.getByRole('button', { name: 'Mute' }))
    expect(screen.getByTestId('talk-state')).toHaveTextContent('Muted. Sakha is not listening.')
    await act(async () => micStreams()[0]?.push({ data: said(), sampleRate: 16000, channels: 1 }))
    expect(socket.frames).toHaveLength(0)
    fireEvent.press(screen.getByRole('button', { name: 'Unmute' }))
    await act(async () => micStreams()[0]?.push({ data: said(), sampleRate: 16000, channels: 1 }))
    expect(socket.frames.length).toBeGreaterThan(0)
  })

  it('reads what the server asks the phone to say, with the voice it allows', async () => {
    const speakText = jest.fn(() => null)
    const socket = await opened({ speakText })
    await act(async () => socket.answer({ type: 'read', text: 'It is at ten.', cloud: false }))
    expect(speakText).toHaveBeenCalledWith('It is at ten.', false, expect.any(Function))
  })

  it('hands over to the Live pill when the server has no front', async () => {
    const onUnavailable = jest.fn()
    const socket = await opened({ onUnavailable })
    await act(async () => socket.drop(NO_FRONT))
    expect(onUnavailable).toHaveBeenCalledTimes(1)
  })

  it('says when it cannot connect, and a tap tries again', async () => {
    const socket = await opened()
    await act(async () => socket.drop(1006))
    expect(screen.getByTestId('talk-state')).toHaveTextContent(
      'Talk could not connect. Tap to try again.',
    )
    fireEvent.press(screen.getByRole('button', { name: 'Try again' }))
    await act(async () => {})
    expect(Socket.all).toHaveLength(2)
  })

  it('says the brain is still on a request until its late turn lands', async () => {
    const changed = jest.fn()
    const socket = await opened({ onChanged: changed })
    await act(async () => socket.answer({ type: 'working', heard: 'Remind me tomorrow' }))
    await act(async () => socket.answer({ type: 'done' }))
    expect(screen.getByTestId('talk-state')).toHaveTextContent(
      'Listening. Sakha is still on your request and will say when it is done.',
    )
    // Another turn the brain answered in time changes nothing of it.
    await act(async () => socket.answer({ type: 'turn', said: 'And?', turn: { reply: 'Yes.' } }))
    expect(screen.getByTestId('talk-state')).toHaveTextContent(/still on your request/)
    await act(async () =>
      socket.answer({
        type: 'turn',
        said: 'Remind me tomorrow',
        turn: { reply: 'Set.' },
        late: true,
      }),
    )
    expect(screen.getByTestId('talk-state')).toHaveTextContent(
      'Listening. Just talk; Sakha answers when you stop.',
    )
    expect(changed).toHaveBeenCalledTimes(2)
  })

  it('says a request is in line when its turn was queued as a task', async () => {
    const socket = await opened({ onChanged: jest.fn() })
    await act(async () => socket.answer({ type: 'working', heard: 'And the rent', queued: true }))
    await act(async () => socket.answer({ type: 'done' }))
    expect(screen.getByTestId('talk-state')).toHaveTextContent(
      'Listening. Your request is in line; Sakha will say when it is done.',
    )
    await act(async () =>
      socket.answer({ type: 'turn', said: 'And the rent', turn: { reply: 'Paid.' }, late: true }),
    )
    expect(screen.getByTestId('talk-state')).toHaveTextContent(
      'Listening. Just talk; Sakha answers when you stop.',
    )
  })

  it('says Sakha needs a yes on the screen when a turn waits for approval', async () => {
    const changed = jest.fn()
    const socket = await opened({ onChanged: changed })
    const card = { id: 'a1', tool: 'send_message', args: {}, names: {} }
    await act(async () =>
      socket.answer({
        type: 'turn',
        said: 'Tell Sita I am late',
        turn: { reply: 'I need your yes to send it.', approvals: [card] },
      }),
    )
    await act(async () => socket.answer({ type: 'done' }))
    expect(screen.getByTestId('talk-state')).toHaveTextContent(
      'Listening. Sakha needs your yes on the screen: the card is at the top of the chat.',
    )
    expect(changed).toHaveBeenLastCalledWith(true)
    // The next turn starts: the card is still in the chat, but the dock is about the new one.
    await act(async () => socket.answer({ type: 'thinking', heard: 'And the rent' }))
    await act(async () =>
      socket.answer({ type: 'turn', said: 'And the rent', turn: { reply: 'Paid.' } }),
    )
    await act(async () => socket.answer({ type: 'done' }))
    expect(screen.getByTestId('talk-state')).toHaveTextContent(
      'Listening. Just talk; Sakha answers when you stop.',
    )
    expect(changed).toHaveBeenLastCalledWith(false)
  })

  it('waits for a tap when the app opened in voice mode: nothing is heard before', async () => {
    micStreams().length = 0
    render(
      <ThemeProvider>
        <TalkPill
          session={talkSession()}
          speakText={() => null}
          onChanged={() => {}}
          onUnavailable={() => {}}
          onEnd={() => {}}
          waitForTap
        />
      </ThemeProvider>,
    )
    await act(async () => {})
    expect(Socket.all).toHaveLength(0)
    expect(micStreams()).toHaveLength(0)
    expect(screen.getByTestId('talk-state')).toHaveTextContent(
      'Tap Start talking when you are ready.',
    )
    fireEvent.press(screen.getByRole('button', { name: 'Start talking' }))
    await act(async () => {})
    expect(Socket.all).toHaveLength(1)
    expect(micStreams()).toHaveLength(1)
  })
})
