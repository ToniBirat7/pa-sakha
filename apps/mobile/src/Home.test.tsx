import { fireEvent, render, screen, waitFor } from '@testing-library/react-native'
import { Home, type SessionLike } from './Home'
import type { Status } from './session'

function fakeSession(start: Status, capture?: SessionLike['capture']) {
  let status = start
  const set = (next: Partial<Status>) => {
    status = { ...status, ...next }
    return Promise.resolve(status)
  }
  const session = {
    restore: jest.fn(() => Promise.resolve(status)),
    signIn: jest.fn(() => set({ signedIn: true })),
    confirmAdult: jest.fn(() => set({ adult: true })),
    capture: jest.fn(
      capture ??
        (() => Promise.resolve({ id: 'd1', status: 'queued' as const, message: 'Got it.' })),
    ),
    signOut: jest.fn(() => set({ signedIn: false, adult: false })),
  }
  return session
}

describe('Home', () => {
  it('walks a new person through sign-in and 18+ to capture', async () => {
    const session = fakeSession({ signedIn: false, adult: false })
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Sign in' }))
    const next = await screen.findByRole('button', { name: 'Continue' })
    expect(next).toBeDisabled()
    fireEvent(screen.getByLabelText('I am 18 or older'), 'valueChange', true)
    fireEvent.press(next)
    expect(await screen.findByLabelText('Capture')).toBeOnTheScreen()
    expect(session.confirmAdult).toHaveBeenCalledTimes(1)
  })

  it('sends a capture, clears the box and shows the reply', async () => {
    const session = fakeSession({ signedIn: true, adult: true })
    render(<Home session={session} />)
    const box = await screen.findByLabelText('Capture')
    fireEvent.changeText(box, '  call Sita about rent ')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Got it.')).toBeOnTheScreen()
    expect(session.capture).toHaveBeenCalledWith('call Sita about rent')
    expect(screen.getByLabelText('Capture').props.value).toBe('')
  })

  it('keeps the words when a send fails', async () => {
    const session = fakeSession({ signedIn: true, adult: true }, () =>
      Promise.reject(new Error('Sakha could not save that. Try again.')),
    )
    render(<Home session={session} />)
    fireEvent.changeText(await screen.findByLabelText('Capture'), 'buy milk')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Sakha could not save that. Try again.')).toBeOnTheScreen()
    expect(screen.getByLabelText('Capture').props.value).toBe('buy milk')
  })

  it('signs out back to the sign-in step', async () => {
    const session = fakeSession({ signedIn: true, adult: true })
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Sign out' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Sign in' })).toBeOnTheScreen())
  })
})
