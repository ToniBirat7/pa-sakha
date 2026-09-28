import type { Schemas } from '@pa-sakha/ts-core'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native'
import { Home, type SessionLike } from './Home'
import type { Status } from './session'

const item = (id: string, title: string, kind = 'task'): Schemas['ItemOut'] => ({
  id,
  title,
  kind,
  status: 'open',
  person: null,
  due_at: null,
  all_day: false,
  remind_at: null,
  direction: null,
})

const morning: Schemas['RitualOut'] = {
  id: 'r1',
  kind: 'morning',
  local_day: '2026-09-29',
  priorities: [{ item_id: 'i1', title: 'Pay rent', why: 'due today' }],
  status: 'sent',
  text: 'Good morning.',
}

function fakeSession(start: Status, overrides: Partial<SessionLike> = {}) {
  let status = start
  const set = (next: Partial<Status>) => {
    status = { ...status, ...next }
    return Promise.resolve(status)
  }
  let items = [item('i1', 'Pay rent'), item('i2', 'Idea for the talk', 'note')]
  let ritual = morning
  const session = {
    restore: jest.fn(() => Promise.resolve(status)),
    signIn: jest.fn(() => set({ signedIn: true })),
    confirmAdult: jest.fn(() => set({ adult: true })),
    signOut: jest.fn(() => set({ signedIn: false, adult: false })),
    capture: jest.fn(() =>
      Promise.resolve({ id: 'd1', status: 'queued' as const, message: 'Got it.' }),
    ),
    settle: jest.fn(() =>
      Promise.resolve({ id: 'd1', status: 'done' as const, message: 'Sorted 1 item.' }),
    ),
    today: jest.fn(() => Promise.resolve({ rituals: [ritual], items })),
    act: jest.fn((id: string) => {
      items = items.filter((i) => i.id !== id)
      return Promise.resolve()
    }),
    accept: jest.fn(() => {
      ritual = { ...ritual, status: 'accepted' }
      return Promise.resolve()
    }),
    ...overrides,
  }
  return session
}

const signedIn = { signedIn: true, adult: true }

describe('Home', () => {
  it('walks a new person through sign-in and 18+ to Today', async () => {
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

  it('signs out back to the sign-in step', async () => {
    render(<Home session={fakeSession(signedIn)} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Sign out' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Sign in' })).toBeOnTheScreen())
  })
})

describe('Today', () => {
  it('shows the morning plan and the open items, and accepts the plan', async () => {
    const session = fakeSession(signedIn)
    render(<Home session={session} />)
    expect(await screen.findByText('Morning plan')).toBeOnTheScreen()
    expect(screen.getByText('Task')).toBeOnTheScreen()
    // A note can be done or dropped, not put off.
    expect(screen.queryByRole('button', { name: 'Later: Idea for the talk' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Later: Pay rent' })).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Accept plan' }))
    expect(await screen.findByText('Accepted')).toBeOnTheScreen()
    expect(session.accept).toHaveBeenCalledWith('r1')
  })

  it('sends a capture, waits for it to be sorted and reloads', async () => {
    const session = fakeSession(signedIn)
    render(<Home session={session} />)
    fireEvent.changeText(await screen.findByLabelText('Capture'), '  call Sita about rent ')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Sorted 1 item.')).toBeOnTheScreen()
    expect(session.capture).toHaveBeenCalledWith('call Sita about rent')
    expect(screen.getByLabelText('Capture').props.value).toBe('')
    expect(session.today).toHaveBeenCalledTimes(2)
  })

  it('keeps the words when a send fails', async () => {
    const session = fakeSession(signedIn, {
      capture: jest.fn(() => Promise.reject(new Error('Sakha is unreachable. Try again.'))),
    })
    render(<Home session={session} />)
    fireEvent.changeText(await screen.findByLabelText('Capture'), 'buy milk')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Sakha is unreachable. Try again.')).toBeOnTheScreen()
    expect(screen.getByLabelText('Capture').props.value).toBe('buy milk')
  })

  it('takes a done item off the list at once', async () => {
    let finish: () => void = () => {}
    const slow = jest.fn(
      (_id: string, _action: string) =>
        new Promise<void>((resolve) => {
          finish = resolve
        }),
    )
    const session = fakeSession(signedIn, { act: slow })
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Done: Pay rent' }))
    // Gone before the API has answered.
    expect(screen.queryByRole('button', { name: 'Done: Pay rent' })).toBeNull()
    await act(async () => finish())
    expect(slow).toHaveBeenCalledWith('i1', 'done')
  })

  it('puts an item back where it was when Sakha refuses', async () => {
    const session = fakeSession(signedIn, {
      act: jest.fn(() => Promise.reject(new Error('Sakha refused that (404).'))),
    })
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Drop: Pay rent' }))
    expect(await screen.findByText('Sakha refused that (404).')).toBeOnTheScreen()
    const rows = screen.getAllByRole('button', { name: /^Done: / })
    expect(rows.map((r) => r.props.accessibilityLabel)).toEqual([
      'Done: Pay rent',
      'Done: Idea for the talk',
    ])
  })
})
