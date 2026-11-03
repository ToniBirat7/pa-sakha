import { act, fireEvent, render, screen } from '@testing-library/react-native'
import { ThemeProvider } from '../theme'
import { LivePill } from './LivePill'
import * as listenModule from './listen'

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
    fireEvent.press(screen.getByRole('button', { name: 'Tap to talk' }))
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
    expect(screen.getByText("Take your time. Tap the wave when you're done.")).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Done talking' }))
    expect(finish).toHaveBeenCalledTimes(1)
    recordSpy.mockReset()
  })
})
