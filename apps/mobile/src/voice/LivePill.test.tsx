import { act, fireEvent, render, screen } from '@testing-library/react-native'
import { ThemeProvider } from '../theme'
import { LivePill } from './LivePill'
import type { Watcher } from './listen'
import * as listenModule from './listen'
import { micStreams, speech } from './testing'

function pill(props: Partial<Parameters<typeof LivePill>[0]> = {}) {
  return (
    <ThemeProvider>
      <LivePill onVoiceTurn={async () => {}} onEnd={() => {}} {...props} />
    </ThemeProvider>
  )
}

describe('LivePill', () => {
  const recordSpy = jest.spyOn(listenModule, 'record')
  beforeEach(() => recordSpy.mockClear())

  it('waits for a tap when the app opened in voice mode', async () => {
    render(pill({ waitForTap: true }))
    await act(async () => {})
    expect(recordSpy).not.toHaveBeenCalled()
    fireEvent.press(screen.getByRole('button', { name: 'Start talking' }))
    await act(async () => {})
    expect(recordSpy).toHaveBeenCalledTimes(1)
  })

  it('does not listen again after a turn while Sakha is still speaking the reply', async () => {
    type OnClip = Parameters<typeof listenModule.record>[1]
    let onClip: OnClip | null = null
    recordSpy.mockImplementation(async (_level, clip) => {
      onClip = clip
      return { finish: () => {}, cancel: () => {}, settle: () => {} }
    })
    let answered: () => void = () => {}
    const onVoiceTurn = () =>
      new Promise<void>((resolve) => {
        answered = resolve
      })
    const { rerender } = render(pill({ onVoiceTurn }))
    await act(async () => {})
    expect(recordSpy).toHaveBeenCalledTimes(1)
    await act(async () => {
      onClip?.({
        heardSpeech: true,
        file: { uri: 'file:///c.ogg', name: 'c.ogg', type: 'audio/ogg' },
      } as never)
    })
    rerender(pill({ onVoiceTurn, externalState: 'speaking' }))
    // The turn's request ends while the reply is still being said: the microphone stays off.
    await act(async () => answered())
    expect(recordSpy).toHaveBeenCalledTimes(1)
    rerender(pill({ onVoiceTurn, externalState: undefined }))
    await act(async () => {})
    expect(recordSpy).toHaveBeenCalledTimes(2)
    recordSpy.mockReset()
  })

  it('always says what it is doing and what a tap does', async () => {
    recordSpy.mockImplementation(async () => ({
      finish: () => {},
      cancel: () => {},
      settle: () => {},
    }))
    const { rerender } = render(pill({ waitForTap: true }))
    await act(async () => {})
    expect(screen.getByTestId('live-state')).toHaveTextContent(
      'Tap Start talking when you are ready.',
    )
    fireEvent.press(screen.getByRole('button', { name: 'Start talking' }))
    await act(async () => {})
    expect(screen.getByTestId('live-state')).toHaveTextContent(
      "Listening. Speak when you're ready.",
    )
    rerender(pill({ waitForTap: true, externalState: 'thinking' }))
    expect(screen.getByTestId('live-state')).toHaveTextContent('Thinking...')
    rerender(pill({ waitForTap: true }))
    await act(async () => {}) // the microphone open again
    fireEvent(screen.getByRole('button', { name: 'Send' }), 'longPress')
    expect(screen.getByTestId('live-state')).toHaveTextContent('Muted. Sakha is not listening.')
    expect(screen.getByRole('button', { name: 'Unmute' })).toBeOnTheScreen()
    fireEvent(screen.getByRole('button', { name: 'Unmute' }), 'longPress')
    await act(async () => {})
    expect(screen.getByTestId('live-state')).toHaveTextContent(
      "Listening. Speak when you're ready.",
    )
    recordSpy.mockReset()
  })

  it('says it is listening only once the microphone is open, changes when it hears speech, and shows the quiet that sends', async () => {
    type Cues = Parameters<typeof listenModule.record>[6]
    type OnClip = Parameters<typeof listenModule.record>[1]
    let cues: Cues | undefined
    let onClip: OnClip | null = null
    let opened: () => void = () => {}
    recordSpy.mockImplementation(
      (_level, clip, _early, _long, _stream, _from, given) =>
        new Promise((resolve) => {
          cues = given
          onClip = clip
          opened = () => resolve({ finish: () => {}, cancel: () => {}, settle: () => {} })
        }),
    )
    render(pill({ onVoiceTurn: () => new Promise(() => {}) }))
    await act(async () => {})
    expect(screen.getByTestId('live-state')).toHaveTextContent('Opening the microphone...')
    expect(screen.queryByRole('button', { name: 'Send' })).toBeNull()
    await act(async () => opened())
    expect(screen.getByTestId('live-state')).toHaveTextContent(
      "Listening. Speak when you're ready.",
    )
    expect(screen.queryByTestId('quiet-drain')).toBeNull()
    act(() => cues?.speech?.())
    expect(screen.getByTestId('live-state')).toHaveTextContent(
      'Go on. A pause sends it, or tap Send.',
    )
    expect(screen.getByTestId('quiet-drain')).toBeOnTheScreen()
    act(() => cues?.quiet?.(0.5))
    await act(async () => {
      onClip?.({
        heardSpeech: true,
        file: { uri: 'file:///c.ogg', name: 'c.ogg', type: 'audio/ogg' },
      } as never)
    })
    expect(screen.getByTestId('live-state')).toHaveTextContent('Sent.')
    await act(() => new Promise((done) => setTimeout(done, 800)))
    expect(screen.getByTestId('live-state')).not.toHaveTextContent('Sent.')
    recordSpy.mockReset()
  })

  it('the dock labels what a tap does, and stands in for the wave without the native view', async () => {
    recordSpy.mockImplementation(async () => ({
      finish: () => {},
      cancel: () => {},
      settle: () => {},
    }))
    const { rerender } = render(pill({ waitForTap: true }))
    await act(async () => {})
    // One action at a time beside End: no mute button.
    expect(screen.queryByRole('button', { name: 'Mute' })).toBeNull()
    fireEvent.press(screen.getByRole('button', { name: 'Start talking' }))
    await act(async () => {})
    expect(screen.getByRole('button', { name: 'Send' })).toBeOnTheScreen()
    rerender(pill({ waitForTap: true, externalState: 'thinking' }))
    expect(screen.queryByRole('button', { name: 'Send' })).toBeNull()
    expect(screen.getByRole('button', { name: 'End voice mode' })).toBeOnTheScreen()
    rerender(pill({ waitForTap: true, externalState: 'speaking', onInterrupt: () => {} }))
    expect(screen.getByRole('button', { name: 'Stop' })).toBeOnTheScreen()
    recordSpy.mockReset()
  })

  it('shows a note about the reply in place of its state line', async () => {
    recordSpy.mockImplementation(async () => ({
      finish: () => {},
      cancel: () => {},
      settle: () => {},
    }))
    render(pill({ externalState: 'speaking', note: 'Voice unavailable, reading on screen.' }))
    await act(async () => {})
    expect(screen.getByTestId('live-state')).toHaveTextContent(
      'Voice unavailable, reading on screen.',
    )
    recordSpy.mockReset()
  })

  it('says so when the microphone could not be opened, and a tap tries again', async () => {
    recordSpy.mockRejectedValueOnce(new Error('no microphone'))
    render(pill())
    await act(async () => {})
    expect(screen.getByTestId('live-state')).toHaveTextContent('Something went wrong.')
    recordSpy.mockImplementation(async () => ({
      finish: () => {},
      cancel: () => {},
      settle: () => {},
    }))
    fireEvent.press(screen.getByRole('button', { name: 'Try again' }))
    await act(async () => {})
    expect(recordSpy).toHaveBeenCalledTimes(2)
    expect(screen.getByTestId('live-state')).toHaveTextContent(
      "Listening. Speak when you're ready.",
    )
    recordSpy.mockReset()
  })

  it('a tap while Sakha speaks stops it and listens at once, not again when the turn ends', async () => {
    type OnClip = Parameters<typeof listenModule.record>[1]
    let onClip: OnClip | null = null
    recordSpy.mockImplementation(async (_level, clip) => {
      onClip = clip
      return { finish: () => {}, cancel: () => {}, settle: () => {} }
    })
    let answered: () => void = () => {}
    const onVoiceTurn = () =>
      new Promise<void>((resolve) => {
        answered = resolve
      })
    const onInterrupt = jest.fn()
    const { rerender } = render(pill({ onVoiceTurn, onInterrupt }))
    await act(async () => {})
    await act(async () => {
      onClip?.({
        heardSpeech: true,
        file: { uri: 'file:///c.ogg', name: 'c.ogg', type: 'audio/ogg' },
      } as never)
    })
    rerender(pill({ onVoiceTurn, onInterrupt, externalState: 'speaking' }))
    expect(screen.getByTestId('live-state')).toHaveTextContent(
      'Sakha is speaking. Stop to talk over it.',
    )
    fireEvent.press(screen.getByRole('button', { name: 'Stop' }))
    expect(onInterrupt).toHaveBeenCalledTimes(1)
    // The chat stops the voice and clears its state: the pill listens while the turn goes on.
    rerender(pill({ onVoiceTurn, onInterrupt, externalState: undefined }))
    await act(async () => {})
    expect(recordSpy).toHaveBeenCalledTimes(2)
    await act(async () => answered())
    expect(recordSpy).toHaveBeenCalledTimes(2)
    recordSpy.mockReset()
  })

  it('with it on, talking over Sakha stops it, and what was said over it is heard first', async () => {
    recordSpy.mockImplementation(async () => ({
      finish: () => {},
      cancel: () => {},
      settle: () => {},
    }))
    micStreams().length = 0
    const onInterrupt = jest.fn()
    const bargeIn = async () => true
    const { rerender } = render(pill({ onInterrupt, bargeIn, externalState: 'speaking' }))
    await act(async () => {})
    expect(recordSpy).not.toHaveBeenCalled()
    const mic = micStreams()[0]
    expect(mic?.mockOptions.audioSource).toBe('voice_communication')
    const over = speech(1601)
    act(() => mic?.push({ data: over.data, sampleRate: 16_000, channels: 1 }))
    await act(() => new Promise((done) => setTimeout(done, 400)))
    expect(onInterrupt).toHaveBeenCalledTimes(1)
    rerender(pill({ onInterrupt, bargeIn, externalState: undefined }))
    await act(async () => {})
    expect(recordSpy).toHaveBeenCalledTimes(1)
    // The listen is handed the open microphone with what was said, and what is said next.
    const handed = recordSpy.mock.calls[0]?.[5] as Watcher
    const taken: ArrayBuffer[] = []
    expect(handed.handOver((pcm) => taken.push(pcm))).not.toBeNull()
    expect(taken).toHaveLength(1)
    expect(new Uint8Array(taken[0] as ArrayBuffer)).toEqual(new Uint8Array(over.data, 0, 3200))
    act(() => mic?.push({ data: speech(1600).data, sampleRate: 16_000, channels: 1 }))
    expect(taken).toHaveLength(2)
    expect(micStreams()).toHaveLength(1) // not closed and opened again
    recordSpy.mockReset()
  })

  it('with it off, the microphone stays closed while Sakha speaks', async () => {
    micStreams().length = 0
    render(pill({ onInterrupt: () => {}, bargeIn: async () => false, externalState: 'speaking' }))
    await act(() => new Promise((done) => setTimeout(done, 50)))
    expect(micStreams()).toHaveLength(0)
  })

  it('keeps listening when the chat draws again with new functions', async () => {
    const cancel = jest.fn()
    recordSpy.mockImplementation(async () => ({ finish: () => {}, cancel, settle: () => {} }))
    const { rerender } = render(
      pill({ onVoiceTurn: async () => {}, onEarlyWords: async () => null }),
    )
    await act(async () => {})
    expect(recordSpy).toHaveBeenCalledTimes(1)
    rerender(pill({ onVoiceTurn: async () => {}, onEarlyWords: async () => null }))
    rerender(pill({ onVoiceTurn: async () => {}, onEarlyWords: async () => null }))
    await act(async () => {})
    expect(recordSpy).toHaveBeenCalledTimes(1)
    expect(cancel).not.toHaveBeenCalled()
    recordSpy.mockReset()
  })

  it('says how a long dump ends, and a tap on the wave ends it', async () => {
    let onLong: () => void = () => {}
    const finish = jest.fn()
    recordSpy.mockImplementation(async (_level, _clip, _early, long) => {
      onLong = long ?? (() => {})
      return { finish, cancel: () => {}, settle: () => {} }
    })
    render(pill())
    await act(async () => {})
    expect(screen.queryByText(/Tap the wave when you're done/)).toBeNull()
    await act(async () => onLong())
    expect(screen.getByText("Take your time. Tap Send when you're done.")).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(finish).toHaveBeenCalledTimes(1)
    recordSpy.mockReset()
  })
})
