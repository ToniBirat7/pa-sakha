import {
  type DeviceFile,
  LOOK_FIRST_MS,
  NOT_COMING,
  ON_IT,
  type Schemas,
  STILL_COMING,
  sentAt,
  type TalkEvents,
  TalkVoice,
  UNSORTED,
  UNSORTED_NOTE,
} from '@pa-sakha/ts-core'
import { DateTimePickerAndroid } from '@react-native-community/datetimepicker'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native'
import { AppState, type AppStateStatus, Linking, RefreshControl } from 'react-native'
import { Home, type Inbox, type SessionLike } from './Home'
import type { Incoming } from './incoming'
import { devicePlatform } from './platform'
import type { Status } from './session'
import { ThemeProvider } from './theme'

const NOTICE = 'I have read who reads what I tell Sakha, and I agree'

import * as listenModule from './voice/listen'
import { LiveSocket, liveVoice, micStreams, speech } from './voice/testing'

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

const episode = (id: string, quote: string): Schemas['EpisodeView'] => ({
  id,
  day: '2026-10-12',
  quote,
  people: ['Ama'],
  places: ['Pokhara'],
  feeling: 'happy',
  sensitivity: 'normal',
  source_event_id: 'd1',
})

const document: Schemas['DocumentOut'] = {
  id: 'a1',
  name: 'plan.pdf',
  mime: 'application/pdf',
  pages: 2,
  mine: false,
  status: 'extracted',
  hidden_chars: 0,
  created_at: '2026-09-29T00:00:00Z',
}

function fakeSession(start: Status, overrides: Partial<SessionLike> = {}) {
  let status = start
  const set = (next: Partial<Status>) => {
    status = { ...status, ...next }
    return Promise.resolve(status)
  }
  let items = [item('i1', 'Pay rent'), item('i2', 'Idea for the talk', 'note')]
  let ritual = morning
  let events: Schemas['CalendarEventOut'][] = []
  let calendar: Schemas['ConnectorOut'] = {
    provider: 'google_calendar',
    status: 'not_connected',
    synced_at: null,
  }
  let security: Schemas['SecurityOut'] = { rotations: [] }
  let sharing: Schemas['SharingOut'] = {
    sharing_until: null,
    captures: 0,
    reads: [],
    reports: [],
    report_reads: [],
  }
  let documents: Schemas['DocumentOut'][] = []
  let refusesDocumentDelete = false
  let onboarded = true
  let facts = [fact('f1', 'Nepa Wholesale'), fact('f2', 'Saturdays', 'pending')]
  let days: Schemas['EpisodeView'][] = []
  let log: Schemas['MessageOut'][] = []
  let older: Schemas['MessageOut'][] = []
  let cards: Schemas['ActionCard'][] = []
  let decided = 'executed' // how the API says the next decision ended
  let refusesDeletion = false
  let asked: Schemas['QuestionCard'][] = []
  let busyReplies = 0 // the next N turns find every model busy
  const putOff = new Set<string>()
  const session = {
    restore: jest.fn(() => Promise.resolve(status)),
    signIn: jest.fn(() => set({ signedIn: true })),
    confirmAdult: jest.fn(() => set({ adult: true })),
    onSignedOut: null as (() => void) | null,
    signOut: jest.fn(() => set({ signedIn: false, adult: false })),
    deleteAccount: jest.fn(() =>
      refusesDeletion
        ? Promise.reject(new Error('Sakha is busy. Try again in a moment.'))
        : set({ signedIn: false, adult: false }),
    ),
    refuseDeletion: () => {
      refusesDeletion = true
    },
    capture: jest.fn(
      (): Promise<Schemas['DumpOut'] | null> =>
        Promise.resolve({ id: 'd1', status: 'queued' as const, message: 'Got it.' }),
    ),
    flush: jest.fn(() => Promise.resolve({ waiting: 0, refused: [] as string[] })),
    sendKept: jest.fn(() => Promise.resolve(0)),
    settle: jest.fn(() => {
      items = [...items, item('i3', 'Call Sita about rent')]
      return Promise.resolve({
        id: 'd1',
        status: 'done' as const,
        message: 'Sorted 1 item.',
        items: [item('i3', 'Call Sita about rent')],
      })
    }),
    forget: jest.fn(() => {
      items = items.filter((i) => i.id !== 'i3')
      return Promise.resolve({ items: 1, facts: 2, facts_kept: 0, people: 1 })
    }),
    today: jest.fn(() => Promise.resolve({ rituals: [ritual], items, events })),
    calendarStatus: jest.fn(() => Promise.resolve(calendar)),
    showCalendar: (next: Schemas['ConnectorOut']) => {
      calendar = next
    },
    connectCalendar: jest.fn(() => Promise.resolve()),
    disconnectCalendar: jest.fn(() => {
      calendar = { ...calendar, status: 'not_connected', synced_at: null }
      return Promise.resolve()
    }),
    securityLog: jest.fn(() => Promise.resolve(security)),
    showSecurity: (next: Schemas['SecurityOut']) => {
      security = next
    },
    debugSharing: jest.fn(() => Promise.resolve(sharing)),
    reportReply: jest.fn((messageId: string, body: Schemas['ReportIn']) => {
      const report = {
        id: 'report-1',
        message_id: messageId,
        reason: body.reason,
        at: '2026-10-20T09:00:00Z',
        crisis: false,
        read: false,
      }
      if (sharing.reports.some((item) => item.message_id === messageId))
        return Promise.resolve(null)
      sharing = { ...sharing, reports: [...sharing.reports, report] }
      return Promise.resolve(report.id)
    }),
    tellTheTeam: jest.fn((_text: string) => Promise.resolve(204)),
    legalUrl: jest.fn((name: string) => `https://api.test/v1/legal/${name}`),
    withdrawReplyReport: jest.fn((messageId: string) => {
      sharing = {
        ...sharing,
        reports: sharing.reports.filter((item) => item.message_id !== messageId),
      }
      return Promise.resolve()
    }),
    showSharing: (next: Schemas['SharingOut']) => {
      sharing = next
    },
    shareForDebugging: jest.fn(() => {
      sharing = { ...sharing, sharing_until: '2026-10-27T09:00:00Z' }
      return Promise.resolve(sharing)
    }),
    stopDebugSharing: jest.fn(() => {
      sharing = { ...sharing, sharing_until: null, captures: 0 }
      return Promise.resolve(sharing)
    }),
    knowledge: jest.fn(() =>
      Promise.resolve({
        groups: facts.filter((f) => f.status !== 'pending').length
          ? [
              {
                domain: 'work',
                facts: facts.filter((f) => f.status !== 'pending'),
                total: facts.filter((f) => f.status !== 'pending').length,
              },
            ]
          : [],
        to_confirm: facts.filter((f) => f.status === 'pending'),
      }),
    ),
    why: jest.fn((id: string) =>
      Promise.resolve({
        fact: facts.find((f) => f.id === id) ?? fact(id, '?'),
        sources: [
          {
            event_id: 'e1',
            text: 'I started at Nepa Wholesale in June',
            occurred_at: '2026-09-20T10:00:00Z',
            source: 'android',
          },
        ],
        history: [
          { version: 1, at: '2026-09-20T10:00:00Z', change: 'add', actor: 'system', reason: '' },
        ],
      }),
    ),
    factsIn: jest.fn((_domain: string, _offset: number) =>
      Promise.resolve<Schemas['FactView'][]>([]),
    ),
    searchKnowledge: jest.fn((_q: string) => Promise.resolve<Schemas['FactView'][]>([])),
    keepDays: (shown: Schemas['EpisodeView'][]) => {
      days = shown
    },
    episodes: jest.fn((limit: number, before?: Pick<Schemas['EpisodeView'], 'day' | 'id'>) => {
      const start = before ? days.findIndex((day) => day.id === before.id) + 1 : 0
      return Promise.resolve(days.slice(start, start + limit))
    }),
    correctEpisode: jest.fn((id: string, change: Schemas['EpisodeChange']) => {
      days = days.map((day) =>
        day.id === id
          ? {
              ...day,
              day: change.day ?? day.day,
              people: change.people ?? day.people,
              places: change.places ?? day.places,
              feeling: change.feeling === undefined ? day.feeling : change.feeling,
            }
          : day,
      )
      return Promise.resolve()
    }),
    deleteEpisode: jest.fn((id: string) => {
      days = days.filter((day) => day.id !== id)
      return Promise.resolve()
    }),
    correct: jest.fn((id: string, value: string) => {
      facts = facts.map((f) => (f.id === id ? { ...f, value } : f))
      return Promise.resolve()
    }),
    confirm: jest.fn((id: string) => {
      facts = facts.map((f) => (f.id === id ? { ...f, status: 'active' } : f))
      return Promise.resolve()
    }),
    deleteFact: jest.fn((id: string) => {
      facts = facts.filter((f) => f.id !== id)
      return Promise.resolve()
    }),
    interview: jest.fn(() => Promise.resolve({ done: onboarded, questions: QUESTIONS })),
    onboard: jest.fn((_answers: Schemas['Answers']) => {
      onboarded = true
      return Promise.resolve({
        crisis: false,
        facts: 2,
        first_plan: 'r1',
        message: 'Nice to meet you, Sita. Your first plan is ready.',
      })
    }),
    notOnboarded: () => {
      onboarded = false
    },
    settings: jest.fn(() =>
      Promise.resolve({
        timezone: 'Asia/Kathmandu',
        morning_at: '06:30:00',
        evening_at: '21:00:00',
        weekly_day: 6,
        rituals_on: true,
        quiet_start: '22:00:00',
        quiet_end: '07:00:00',
        nudge_budget: 3,
        muted: [],
      }),
    ),
    saveSettings: jest.fn((settings: Schemas['SettingsIn']) => Promise.resolve(settings)),
    showDocuments: (next: Schemas['DocumentOut'][]) => {
      documents = next
    },
    refuseDocumentDelete: () => {
      refusesDocumentDelete = true
    },
    documents: jest.fn(() => Promise.resolve(documents)),
    deleteDocument: jest.fn((id: string) => {
      if (refusesDocumentDelete) return Promise.reject(new Error('Sakha refused that (422).'))
      documents = documents.filter((doc) => doc.id !== id)
      return Promise.resolve()
    }),
    shareDownload: jest.fn((_path: string, _name: string, _mime: string) => Promise.resolve()),
    pick: jest.fn(() =>
      Promise.resolve<DeviceFile | null>({
        uri: 'file:///cache/plan.pdf',
        name: 'plan.pdf',
        type: 'application/pdf',
      }),
    ),
    keepLink: jest.fn((_url: string) => {
      documents = [
        { ...document, id: 'a2', name: 'example.com', mime: 'text/html', pages: 1 },
        ...documents,
      ]
      return Promise.resolve({
        id: 'a2',
        pages: 1,
        status: 'extracted',
        hidden_chars: 0,
        queued: false,
        event_id: null,
      })
    }),
    keep: jest.fn((_file: DeviceFile, mine: boolean) => {
      documents = [{ ...document, mine }, ...documents]
      return Promise.resolve({
        id: 'a1',
        pages: 2,
        status: 'extracted',
        hidden_chars: 0,
        queued: mine,
        event_id: mine ? 'd1' : null,
      })
    }),
    audit: jest.fn(() =>
      Promise.resolve([
        {
          tool: 'calendar_for',
          outcome: 'allowed',
          at: '2026-09-28T09:00:00Z',
          args: {},
          reason: '',
          tainted: false,
          approver: 'policy',
        },
      ]),
    ),
    pages: jest.fn(() =>
      Promise.resolve([
        {
          path: 'core.md',
          markdown: '# About you\n- works at Nepa Wholesale',
          cites: [],
          compiled_at: '2026-09-28T09:00:00Z',
          version: 1,
        },
      ]),
    ),
    showEvents: (next: Schemas['CalendarEventOut'][]) => {
      events = next
    },
    act: jest.fn((id: string) => {
      items = items.filter((i) => i.id !== id)
      return Promise.resolve()
    }),
    accept: jest.fn(() => {
      ritual = { ...ritual, status: 'accepted' }
      return Promise.resolve()
    }),
    conversation: jest.fn((before?: string) => Promise.resolve(before ? older : log)),
    longConversation: () => {
      log = Array.from({ length: 50 }, (_, n) =>
        message(`m${n + 2}`, 'user', 'chat', `said ${n + 2}`),
      )
      older = [message('m1', 'user', 'chat', 'said first')]
    },
    approvals: jest.fn(() => Promise.resolve(cards)),
    say: jest.fn((text: string) => {
      const held = busyReplies > 0
      busyReplies = Math.max(0, busyReplies - 1)
      const reply = held ? 'Sakha is busy right now.' : 'Pay rent first.'
      log = [
        ...log,
        message(`u${log.length}`, 'user', 'chat', text),
        message(`a${log.length}`, 'assistant', held ? 'held' : 'chat', reply),
      ]
      return Promise.resolve({
        reply,
        disclosure: log.length === 2 ? 'Sakha is an AI, not a person.' : null,
        crisis: false,
        held,
        provider_data: false,
        citations: [] as Schemas['CitationOut'][],
        approvals: [] as Schemas['ActionCard'][],
      } as Schemas['TurnOut'])
    }),
    questions: jest.fn(() => Promise.resolve(asked)),
    tasks: jest.fn(() => Promise.resolve([] as Schemas['TaskOut'][])),
    inbox: jest.fn(() =>
      Promise.resolve({
        questions: asked.filter((q) => !putOff.has(q.id)),
        approvals: cards.filter((a) => !putOff.has(a.id)),
        to_confirm: facts.filter((f) => f.status === 'pending' && !putOff.has(f.id)),
      }),
    ),
    later: jest.fn((_kind: string, id: string) => {
      putOff.add(id)
      return Promise.resolve('2026-10-11T15:15:00Z')
    }),
    coverage: jest.fn(() =>
      Promise.resolve<Schemas['CoverageLine'][]>([
        {
          area: 'Goals and projects',
          state: 'told',
          says: '1 goal.',
          as_of: '2026-09-28T09:00:00Z',
        },
        {
          area: 'Money',
          state: 'not_seen',
          says: 'I do not see your bank, wallet or card. I know only the amounts you tell me.',
          as_of: null,
        },
      ]),
    ),
    answer: jest.fn((id: string, chosen: string[], other: string | null, skip = false) => {
      asked = asked.filter((q) => q.id !== id)
      if (skip) return Promise.resolve(null)
      const said = [...chosen, ...(other ? [other] : [])].join(', ')
      log = [
        ...log,
        message(`u${log.length}`, 'user', 'chat', `A: ${said}`),
        message(`a${log.length}`, 'assistant', 'chat', `Done: ${said}.`),
      ]
      return Promise.resolve({
        reply: `Done: ${said}.`,
        disclosure: null,
        crisis: false,
        held: false,
        citations: [],
        approvals: [],
      })
    }),
    ask: (multi = false) => {
      asked = [
        {
          id: 'q1',
          header: 'Which meeting',
          question: 'Which meeting should I move?',
          options: ['The dentist on Tuesday', 'The review with Prakash'],
          multi,
          tainted: false,
          expires_at: '2026-10-04T00:00:00Z',
        },
      ]
    },
    decide: jest.fn((id: string) => {
      cards = cards.filter((c) => c.id !== id)
      return Promise.resolve(decided)
    }),
    decidesAs: (status: string) => {
      decided = status
    },
    busyNext: () => {
      busyReplies = 1
    },
    answerLate: () => {
      log = [...log, message(`l${log.length}`, 'assistant', 'chat:late', 'Pay rent first, sorry.')]
    },
    askApproval: () => {
      cards = [
        {
          id: 'c1',
          tool: 'forget_fact',
          args: { fact_id: 'f1' },
          provenance: { fact_id: 'user' },
          names: { fact_id: 'Sita: birthday 12 October' },
          reason: 'Deleting needs your approval.',
          tainted: false,
          expires_at: '2026-10-01T00:00:00Z',
        },
      ]
    },
    ...overrides,
  }
  return session
}

// The fixtures' messages were sent a moment before a test that waits for a late reply.
const SENT = Date.parse('2026-09-30T10:00:05Z')

const message = (id: string, role: string, kind: string, text: string): Schemas['MessageOut'] => ({
  id,
  role,
  kind,
  text,
  at: '2026-09-30T10:00:00Z',
  cited: [],
  citations: [],
  nudge_id: null,
  disclosed: false,
  disclosure: null,
  crisis: false,
  provider_data: false,
})

const fact = (id: string, value: string, status = 'active'): Schemas['FactView'] => ({
  id,
  subject: 'you',
  predicate: id === 'f1' ? 'works at' : 'runs on',
  value,
  status,
  domain: id === 'f1' ? 'work' : 'daily_routine',
  kind: 'attribute',
  object: null,
  sensitivity: 'normal',
  confidence: 0.9,
  trust: 'user',
  attribution: 'self',
  recorded_at: '2026-09-20T10:00:00Z',
  valid_from: null,
  valid_to: null,
  sources: [],
})

const signedIn = { signedIn: true, adult: true }

jest.mock('@react-native-community/datetimepicker', () => ({
  DateTimePickerAndroid: { open: jest.fn() },
}))

beforeEach(() => jest.mocked(DateTimePickerAndroid.open).mockClear())
// The app opens in Live by default (A-93); tests of the chat's composer start with it off, and
// the tests of that default remove the setting.
beforeEach(() => devicePlatform.vault.set('open_in_live', 'false'))

const QUESTIONS: Schemas['QuestionOut'][] = [
  { id: 'name', prompt: 'What should I call you?', kind: 'text', choices: [] },
  { id: 'morning_at', prompt: 'When would you like your morning plan?', kind: 'time', choices: [] },
  { id: 'goals', prompt: 'What matters most this month?', kind: 'list', choices: [] },
  { id: 'style', prompt: 'How should I help?', kind: 'choice', choices: ['brief', 'detailed'] },
]

async function openToday(
  session: ReturnType<typeof fakeSession> = fakeSession(signedIn),
  props: Omit<Parameters<typeof Home>[0], 'session'> = {},
) {
  const rendered = render(<Home session={session} initialScreen="today" {...props} />)
  await screen.findByRole('button', { name: 'Back to chat' })
  return { session, ...rendered }
}

async function openSettings(session: ReturnType<typeof fakeSession> = fakeSession(signedIn)) {
  const rendered = render(<Home session={session} initialScreen="settings" />)
  await screen.findByRole('button', { name: 'Back to chat' })
  return { session, ...rendered }
}

describe('Home', () => {
  it('walks a new person through sign-in and 18+ to the voice home and Today', async () => {
    const session = fakeSession({ signedIn: false, adult: false })
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Sign in' }))
    const next = await screen.findByRole('button', { name: 'Continue' })
    expect(next).toBeDisabled()
    fireEvent(screen.getByLabelText('I am 18 or older'), 'valueChange', true)
    expect(next).toBeDisabled()
    expect(screen.getByText('Who reads what you tell Sakha')).toBeOnTheScreen()
    const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(true)
    fireEvent.press(screen.getByRole('link', { name: 'Privacy policy' }))
    expect(open).toHaveBeenCalledWith('https://api.test/v1/legal/privacy')
    open.mockRestore()
    fireEvent(screen.getByLabelText(NOTICE), 'valueChange', true)
    fireEvent.press(next)
    fireEvent.press(await screen.findByRole('button', { name: "Today's plan" }))
    expect(await screen.findByLabelText('Capture')).toBeOnTheScreen()
    expect(session.confirmAdult).toHaveBeenCalledTimes(1)
  })

  it('signs out back to the sign-in step', async () => {
    await openToday()
    fireEvent.press(await screen.findByRole('button', { name: 'Sign out' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Sign in' })).toBeOnTheScreen())
  })
})

describe('Today', () => {
  it('shows the morning plan and the open items, and accepts the plan', async () => {
    const { session } = await openToday()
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
    const { session } = await openToday()
    fireEvent.changeText(await screen.findByLabelText('Capture'), '  call Sita about rent ')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Sorted 1 item.')).toBeOnTheScreen()
    expect(session.capture).toHaveBeenCalledWith('call Sita about rent')
    expect(screen.getByLabelText('Capture').props.value).toBe('')
    expect(session.today).toHaveBeenCalledTimes(2)
  })

  it('stops saying "Sorting" for a capture still unsorted when it stops looking', async () => {
    const session = fakeSession(signedIn)
    jest
      .mocked(session.settle)
      .mockResolvedValueOnce({ id: 'd1', status: 'queued', message: 'Got it.', items: [] })
    await openToday(session)
    fireEvent.changeText(await screen.findByLabelText('Capture'), 'call Sita about rent')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText(UNSORTED)).toBeOnTheScreen()
    expect(screen.getByText(UNSORTED_NOTE)).toBeOnTheScreen()
    expect(screen.queryByText('Sorting')).toBeNull()
    expect(screen.getByLabelText('Capture').props.value).toBe('') // stored: not sent twice
  })

  it('keeps a file someone else wrote without sorting it', async () => {
    const { session } = await openToday()
    fireEvent.press(await screen.findByRole('button', { name: 'Add a file' }))
    expect(await screen.findByText('plan.pdf')).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Keep' }))
    expect(await screen.findByText('Kept plan.pdf. Ask about it in Chat.')).toBeOnTheScreen()
    expect(session.keep).toHaveBeenCalledWith(expect.objectContaining({ name: 'plan.pdf' }), false)
    expect(session.settle).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Add a file' })).toBeOnTheScreen()
    expect(await screen.findByText('2 pages, from someone else')).toBeOnTheScreen()
    await waitFor(() => expect(session.documents).toHaveBeenCalledTimes(2))
  })

  it('keeps a page from a pasted link, never sorted', async () => {
    const { session } = await openToday()
    const keep = await screen.findByRole('button', { name: 'Keep the page' })
    expect(keep).toBeDisabled()
    fireEvent.changeText(screen.getByLabelText('A link to keep'), ' https://www.example.com/a ')
    fireEvent.press(keep)
    expect(
      await screen.findByText('Kept the page from example.com. Ask about it in Chat.'),
    ).toBeOnTheScreen()
    expect(session.keepLink).toHaveBeenCalledWith('https://www.example.com/a')
    expect(screen.getByLabelText('A link to keep').props.value).toBe('')
    expect(await screen.findByText('example.com')).toBeOnTheScreen()
    await waitFor(() => expect(session.documents).toHaveBeenCalledTimes(2))
  })

  it('lists kept files with their metadata and reloads them on refresh', async () => {
    const session = fakeSession(signedIn)
    session.showDocuments([document])
    await openToday(session)
    expect(await screen.findByText('plan.pdf')).toBeOnTheScreen()
    expect(screen.getByText('2 pages, from someone else')).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Delete plan.pdf' })).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Download plan.pdf' })).toBeOnTheScreen()
    fireEvent(screen.UNSAFE_getByType(RefreshControl), 'refresh')
    await waitFor(() => expect(session.documents).toHaveBeenCalledTimes(2))
  })

  it('downloads a kept file with its name and content type', async () => {
    const session = fakeSession(signedIn)
    session.showDocuments([document])
    await openToday(session)
    fireEvent.press(await screen.findByRole('button', { name: 'Download plan.pdf' }))
    await waitFor(() =>
      expect(session.shareDownload).toHaveBeenCalledWith(
        '/v1/documents/a1/file',
        'plan.pdf',
        'application/pdf',
      ),
    )
  })

  it('still shows Today when the file list cannot be read', async () => {
    const session = fakeSession(signedIn, {
      documents: jest.fn(() => Promise.reject(new Error('Files could not be loaded.'))),
    })
    await openToday(session)
    expect(await screen.findByText('Pay rent')).toBeOnTheScreen()
    expect(await screen.findByText('Files could not be loaded.')).toBeOnTheScreen()
  })

  it('deletes a kept file and says which one left', async () => {
    const session = fakeSession(signedIn)
    session.showDocuments([document])
    await openToday(session)
    fireEvent.press(await screen.findByRole('button', { name: 'Delete plan.pdf' }))
    expect(await screen.findByText('Deleted plan.pdf.')).toBeOnTheScreen()
    expect(session.deleteDocument).toHaveBeenCalledWith('a1')
    expect(screen.queryByText('plan.pdf')).toBeNull()
  })

  it('keeps a file visible and shows the error when deletion is refused', async () => {
    const session = fakeSession(signedIn)
    session.showDocuments([document])
    session.refuseDocumentDelete()
    await openToday(session)
    fireEvent.press(await screen.findByRole('button', { name: 'Delete plan.pdf' }))
    expect(await screen.findByText('Sakha refused that (422).')).toBeOnTheScreen()
    expect(screen.getByText('plan.pdf')).toBeOnTheScreen()
  })

  it('says why a link could not be kept and leaves it in the box', async () => {
    const session = fakeSession(signedIn, {
      keepLink: jest.fn(() => Promise.reject(new Error('That page could not be reached.'))),
    })
    await openToday(session)
    fireEvent.changeText(await screen.findByLabelText('A link to keep'), 'https://x.test')
    fireEvent.press(screen.getByRole('button', { name: 'Keep the page' }))
    expect(await screen.findByText('That page could not be reached.')).toBeOnTheScreen()
    expect(screen.getByLabelText('A link to keep').props.value).toBe('https://x.test')
  })

  it('sorts a file the person wrote like a capture', async () => {
    const { session } = await openToday()
    fireEvent.press(await screen.findByRole('button', { name: 'Add a file' }))
    fireEvent(await screen.findByLabelText('I wrote this'), 'valueChange', true)
    fireEvent.press(screen.getByRole('button', { name: 'Keep' }))
    expect(await screen.findByText('Sorted 1 item.')).toBeOnTheScreen()
    expect(session.keep).toHaveBeenCalledWith(expect.objectContaining({ name: 'plan.pdf' }), true)
    expect(session.settle).toHaveBeenCalledWith(expect.objectContaining({ id: 'd1' }))
  })

  it('leaves the file chosen when it cannot be kept, and lets the person back out', async () => {
    const session = fakeSession(signedIn, {
      keep: jest.fn(() => Promise.reject(new Error('Files up to 10 MB for now.'))),
    })
    await openToday(session)
    fireEvent.press(await screen.findByRole('button', { name: 'Add a file' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Keep' }))
    expect(await screen.findByText('Files up to 10 MB for now.')).toBeOnTheScreen()
    expect(screen.getByText('plan.pdf')).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Not now: plan.pdf' }))
    expect(screen.queryByText('plan.pdf')).toBeNull()
  })

  it('keeps the words when a send fails', async () => {
    const session = fakeSession(signedIn, {
      capture: jest.fn(() => Promise.reject(new Error('Sakha is unreachable. Try again.'))),
    })
    await openToday(session)
    fireEvent.changeText(await screen.findByLabelText('Capture'), 'buy milk')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Sakha is unreachable. Try again.')).toBeOnTheScreen()
    expect(screen.getByLabelText('Capture').props.value).toBe('buy milk')
  })

  it('says a capture is kept on the phone when Sakha cannot be reached', async () => {
    const session = fakeSession(signedIn, { capture: jest.fn(() => Promise.resolve(null)) })
    await openToday(session)
    fireEvent.changeText(await screen.findByLabelText('Capture'), 'buy milk')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(
      await screen.findByText(
        '1 capture is kept on this phone. Sakha gets it when it can be reached.',
      ),
    ).toBeOnTheScreen()
    expect(screen.getByLabelText('Capture').props.value).toBe('')
  })

  it('puts back in the box what the API refused from the kept captures', async () => {
    const session = fakeSession(signedIn, {
      flush: jest.fn(() => Promise.resolve({ waiting: 0, refused: ['too much'] })),
    })
    await openToday(session)
    await waitFor(() => expect(screen.getByLabelText('Capture').props.value).toBe('too much'))
    expect(
      screen.getByText('Sakha could not take something you wrote earlier. It is back in the box.'),
    ).toBeOnTheScreen()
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
    await openToday(session)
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
    await openToday(session)
    fireEvent.press(await screen.findByRole('button', { name: 'Drop: Pay rent' }))
    expect(await screen.findByText('Sakha refused that (404).')).toBeOnTheScreen()
    const rows = screen.getAllByRole('button', { name: /^Done: / })
    expect(rows.map((r) => r.props.accessibilityLabel)).toEqual([
      'Done: Pay rent',
      'Done: Idea for the talk',
    ])
  })
})

describe('the last capture and the calendar', () => {
  it('shows what a capture became, and deletes it with what came from it', async () => {
    const { session } = await openToday()
    fireEvent.changeText(await screen.findByLabelText('Capture'), 'call Sita about rent')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Last capture')).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Done: Call Sita about rent' })).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Delete what I said' }))
    expect(
      await screen.findByText('Deleted what you said, with 1 item and 2 memories from it.'),
    ).toBeOnTheScreen()
    expect(session.forget).toHaveBeenCalledWith('d1')
    expect(screen.queryByText('Last capture')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Done: Call Sita about rent' })).toBeNull()
  })

  it('shows the calendar only when the day has events', async () => {
    const empty = fakeSession(signedIn)
    const { unmount } = await openToday(empty)
    await screen.findByText('Morning plan')
    expect(screen.queryByText('Calendar')).toBeNull()
    unmount()
    const busy = fakeSession(signedIn)
    busy.showEvents([
      {
        title: 'Supervisor meeting',
        location: 'Room 4',
        start: '2026-09-29T03:15:00Z',
        end: '2026-09-29T04:15:00Z',
        all_day: false,
      },
      { title: 'Dashain', location: '', start: '', end: '', all_day: true },
    ])
    await openToday(busy)
    expect(await screen.findByText('Calendar')).toBeOnTheScreen()
    expect(screen.getByText(/Supervisor meeting/)).toBeOnTheScreen()
    expect(screen.getByText(/\(Room 4\)/)).toBeOnTheScreen()
    expect(screen.getByText(/All day/)).toBeOnTheScreen()
  })
})

describe('Chat', () => {
  async function openChat(session = fakeSession(signedIn)) {
    render(<Home session={session} />)
    expect(
      await screen.findByText('Ask about your day, or tell Sakha what you need.'),
    ).toBeOnTheScreen()
    return session
  }

  it('reads back past the latest page of a long conversation', async () => {
    const session = fakeSession(signedIn)
    session.longConversation()
    render(<Home session={session} />)
    expect(await screen.findByText('said 2')).toBeOnTheScreen()
    expect(screen.queryByText('said first')).toBeNull()
    fireEvent.press(screen.getByRole('button', { name: 'Earlier messages' }))
    expect(await screen.findByText('said first')).toBeOnTheScreen()
    expect(session.conversation).toHaveBeenLastCalledWith('m2')
    // A short page is the start of the conversation: nothing further back to ask for.
    expect(screen.queryByRole('button', { name: 'Earlier messages' })).toBeNull()
  })

  it('sends a message and shows the reply with the AI notice', async () => {
    const session = await openChat()
    fireEvent.changeText(screen.getByLabelText('Message'), 'What first?')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Pay rent first.')).toBeOnTheScreen()
    expect(screen.getByText('What first?')).toBeOnTheScreen()
    expect(screen.getByText('Sakha is an AI, not a person.')).toBeOnTheScreen()
    expect(session.say).toHaveBeenCalledWith(
      'What first?',
      expect.any(Function),
      expect.any(String),
      false,
    )
  })

  it('reads one reply aloud at a time, and a second tap stops it', async () => {
    const Speech = jest.requireMock<{ stop: jest.Mock }>('expo-speech')
    await openChat()
    fireEvent.changeText(screen.getByLabelText('Message'), 'What first?')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Pay rent first.')).toBeOnTheScreen()
    Speech.stop.mockClear()
    fireEvent.press(screen.getByRole('button', { name: 'Read aloud' }))
    expect(await screen.findByRole('button', { name: 'Stop reading' })).toBeOnTheScreen()
    // The second tap stops the voice and starts none: two voices never say one reply.
    const before = Speech.stop.mock.calls.length
    fireEvent.press(screen.getByRole('button', { name: 'Stop reading' }))
    expect(await screen.findByRole('button', { name: 'Read aloud' })).toBeOnTheScreen()
    expect(Speech.stop.mock.calls.length).toBeGreaterThan(before)
    expect(screen.queryByRole('button', { name: 'Stop reading' })).toBeNull()
  })

  it('reports a finished Sakha reply and withdraws it', async () => {
    const session = await openChat()
    fireEvent.changeText(screen.getByLabelText('Message'), 'What first?')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Pay rent first.')).toBeOnTheScreen()
    expect(screen.queryByRole('button', { name: /Report Sakha reply: What first/ })).toBeNull()
    fireEvent.press(screen.getByRole('button', { name: /Report Sakha reply: Pay rent first/ }))
    expect(screen.getByText(/Sending lets the Sakha team read this one reply/)).toBeOnTheScreen()
    expect(screen.getByText('0/500 characters')).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Send report' })).toBeDisabled()
    fireEvent.press(screen.getByRole('button', { name: 'Cancel' }))
    expect(session.reportReply).not.toHaveBeenCalled()
    fireEvent.press(screen.getByRole('button', { name: /Report Sakha reply: Pay rent first/ }))
    fireEvent.press(screen.getByRole('radio', { name: 'Wrong' }))
    fireEvent.changeText(screen.getByLabelText('Note (optional)'), 'Wrong date')
    fireEvent.press(screen.getByRole('button', { name: 'Send report' }))
    await waitFor(() =>
      expect(session.reportReply).toHaveBeenCalledWith('a0', {
        reason: 'wrong',
        note: 'Wrong date',
      }),
    )
    expect(await screen.findByText('Reported.')).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: /Withdraw report for Sakha reply/ }))
    await waitFor(() => expect(session.withdrawReplyReport).toHaveBeenCalledWith('a0'))
    expect(await screen.findByText('Report withdrawn.')).toBeOnTheScreen()
  })

  it('keeps the report note after failure and shows an existing report', async () => {
    const session = await openChat()
    fireEvent.changeText(screen.getByLabelText('Message'), 'What first?')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Pay rent first.')).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: /Report Sakha reply/ }))
    fireEvent.press(screen.getByRole('radio', { name: 'Other' }))
    fireEvent.changeText(screen.getByLabelText('Note (optional)'), 'Please check')
    jest.mocked(session.reportReply).mockRejectedValueOnce(new TypeError('Network request failed'))
    fireEvent.press(screen.getByRole('button', { name: 'Send report' }))
    expect(await screen.findByText('Could not send report. Try again.')).toBeOnTheScreen()
    expect(screen.getByLabelText('Note (optional)')).toHaveProp('value', 'Please check')
    jest.mocked(session.reportReply).mockResolvedValueOnce(null)
    fireEvent.press(screen.getByRole('button', { name: 'Send report' }))
    expect(await screen.findByText('This reply was already reported.')).toBeOnTheScreen()
  })

  it('sends the same words again under the id they had', async () => {
    const session = await openChat()
    jest.mocked(session.say).mockRejectedValueOnce(new TypeError('Network request failed'))
    fireEvent.changeText(screen.getByLabelText('Message'), 'What first?')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(screen.getByLabelText('Message')).toHaveProp('value', 'What first?'))
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Pay rent first.')).toBeOnTheScreen()
    const [first, again] = jest.mocked(session.say).mock.calls
    expect(first?.[2]).toEqual(expect.any(String))
    expect(again?.[2]).toBe(first?.[2])
  })

  it('shows the message at once and the reply while it is written', async () => {
    const session = await openChat()
    let end = () => {}
    const say = jest.mocked(session.say)
    const real = say.getMockImplementation()
    say.mockImplementationOnce(async (text: string, show?: (written: string) => void) => {
      show?.('Pay rent')
      await new Promise<void>((resolve) => {
        end = resolve
      })
      return (real as NonNullable<typeof real>)(text)
    })
    fireEvent.changeText(screen.getByLabelText('Message'), 'What first?')
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByLabelText('Sakha: Pay rent')).toBeOnTheScreen()
    expect(screen.getByLabelText('You: What first?')).toBeOnTheScreen()
    expect(screen.getByLabelText('Message').props.value).toBe('')
    await act(async () => end())
    expect(await screen.findByLabelText('Sakha: Pay rent first.')).toBeOnTheScreen()
    expect(screen.queryByLabelText('Sakha: Pay rent')).toBeNull()
    expect(screen.getAllByLabelText('You: What first?')).toHaveLength(1)
  })

  it('shows a held reply answered later without leaving the screen', async () => {
    jest.useFakeTimers({ now: SENT })
    try {
      const session = await openChat()
      session.busyNext()
      fireEvent.changeText(screen.getByLabelText('Message'), 'What first?')
      fireEvent.press(screen.getByRole('button', { name: 'Send' }))
      expect(await screen.findByText('Sakha is busy right now.')).toBeOnTheScreen()
      session.answerLate()
      await act(async () => {
        jest.advanceTimersByTime(LOOK_FIRST_MS)
      })
      expect(await screen.findByText('Answered later')).toBeOnTheScreen()
      // Long press reveals the timestamp (A30).
      fireEvent(screen.getByLabelText('Sakha: Pay rent first, sorry.'), 'longPress')
      expect(screen.getAllByText(sentAt('2026-09-30T10:00:00Z')).length).toBeGreaterThan(0)
      expect(screen.getByText('Pay rent first, sorry.')).toBeOnTheScreen()
    } finally {
      jest.useRealTimers()
    }
  })

  it('says Sakha is on a message that a task answers, until the task lands', async () => {
    const session = fakeSession(signedIn)
    jest
      .mocked(session.conversation)
      .mockResolvedValue([message('u1', 'user', 'chat', 'The rent?')])
    const task = {
      id: 't1',
      kind: 'turn',
      status: 'queued',
      source: 'talk',
      title: 'The rent?',
      say: null,
      tainted: false,
      created_at: '2026-09-30T10:00:00Z',
      finished_at: null,
      reply_id: null,
      turn_id: 'u1',
    } as Schemas['TaskOut']
    jest.mocked(session.tasks).mockResolvedValue([task])
    render(<Home session={session} />)
    expect(await screen.findByText(ON_IT)).toBeOnTheScreen()
    expect(screen.queryByText(STILL_COMING)).toBeNull()
  })

  it('says a message will not be answered once it has stopped looking', async () => {
    jest.useFakeTimers({ now: SENT })
    try {
      const session = fakeSession(signedIn)
      jest
        .mocked(session.conversation)
        .mockResolvedValue([message('u1', 'user', 'chat', 'What first?')])
      render(<Home session={session} />)
      expect(await screen.findByText(STILL_COMING)).toBeOnTheScreen()
      await act(async () => {
        await jest.advanceTimersByTimeAsync(36 * 60_000) // past the 35 minutes it looks for
      })
      expect(await screen.findByText(NOT_COMING)).toBeOnTheScreen()
      expect(screen.queryByText(STILL_COMING)).toBeNull()
    } finally {
      jest.useRealTimers()
    }
  })

  it('keeps what a reply cited and the AI notice when the conversation is read again', async () => {
    const session = fakeSession(signedIn)
    const reply = {
      ...message('a1', 'assistant', 'chat', 'Sita turns 30 on 12 October.'),
      citations: [{ fact_id: 'f1', subject: 'Sita', predicate: 'birthday', value: '12 October' }],
      disclosed: true,
      disclosure: 'Sakha is an AI, not a person.',
    }
    jest
      .mocked(session.conversation)
      .mockResolvedValue([message('u1', 'user', 'chat', 'When is Sita turning 30?'), reply])
    render(<Home session={session} />)
    expect(await screen.findByText('Sita turns 30 on 12 October.')).toBeOnTheScreen()
    expect(screen.getByText('Sakha is an AI, not a person.')).toBeOnTheScreen()
    // The facts it used are behind Sources, not written under the reply (report 40, A32).
    expect(screen.queryByText(/Sita birthday 12 October/)).toBeNull()
    fireEvent.press(screen.getByRole('button', { name: 'Sources' }))
    expect(screen.getByText('What Sakha used')).toBeOnTheScreen()
    expect(screen.getByText('Sita birthday 12 October')).toBeOnTheScreen()
  })

  it('shows no Sources button under a reply that cited nothing', async () => {
    const session = fakeSession(signedIn)
    jest
      .mocked(session.conversation)
      .mockResolvedValue([
        message('u1', 'user', 'chat', 'Hello'),
        message('a1', 'assistant', 'chat', 'Namaste.'),
      ])
    render(<Home session={session} />)
    expect(await screen.findByText('Namaste.')).toBeOnTheScreen()
    expect(screen.queryByRole('button', { name: 'Sources' })).toBeNull()
  })

  it('lists two cited facts, corrects one and forgets the other after a second tap', async () => {
    const session = fakeSession(signedIn)
    const reply = {
      ...message('a1', 'assistant', 'chat', 'Sita turns 30 on 12 October, in Pokhara.'),
      citations: [
        { fact_id: 'f1', subject: 'Sita', predicate: 'birthday', value: '12 October' },
        { fact_id: 'f2', subject: 'Sita', predicate: 'lives in', value: 'Pokhara' },
      ],
    }
    jest
      .mocked(session.conversation)
      .mockResolvedValue([message('u1', 'user', 'chat', 'When is Sita turning 30?'), reply])
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Sources' }))
    expect(screen.getByText('Sita birthday 12 October')).toBeOnTheScreen()
    expect(screen.getByText('Sita lives in Pokhara')).toBeOnTheScreen()

    fireEvent.press(screen.getByRole('button', { name: 'Correct Sita birthday 12 October' }))
    fireEvent.changeText(screen.getByLabelText('New value for Sita birthday'), '14 October')
    fireEvent.press(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Sita birthday 14 October')).toBeOnTheScreen()
    expect(session.correct).toHaveBeenCalledWith('f1', '14 October')

    fireEvent.press(screen.getByRole('button', { name: 'Forget Sita lives in Pokhara' }))
    expect(session.deleteFact).not.toHaveBeenCalled()
    fireEvent.press(screen.getByRole('button', { name: 'Forget it' }))
    await waitFor(() => expect(session.deleteFact).toHaveBeenCalled())
    expect(screen.queryByText('Sita lives in Pokhara')).toBeNull()
    expect(session.deleteFact).toHaveBeenCalledWith('f2')
  })

  it('says at once that a message from days ago will not be answered', async () => {
    jest.useFakeTimers({ now: SENT + 3 * 24 * 3_600_000 })
    try {
      const session = fakeSession(signedIn)
      jest
        .mocked(session.conversation)
        .mockResolvedValue([message('u1', 'user', 'chat', 'What first?')])
      render(<Home session={session} />)
      expect(await screen.findByText(NOT_COMING)).toBeOnTheScreen()
    } finally {
      jest.useRealTimers()
    }
  })

  it('asks nothing about a held reply in the background, and looks at once when back', async () => {
    const listeners: ((state: AppStateStatus) => void)[] = []
    jest.mocked(AppState.addEventListener).mockImplementation((_type, listener) => {
      listeners.push(listener as (state: AppStateStatus) => void)
      return { remove: jest.fn() }
    })
    const tell = async (state: AppStateStatus) => {
      await act(async () => {
        for (const listener of listeners) listener(state)
      })
    }
    jest.useFakeTimers({ now: SENT })
    try {
      const session = await openChat()
      session.busyNext()
      fireEvent.changeText(screen.getByLabelText('Message'), 'What first?')
      fireEvent.press(screen.getByRole('button', { name: 'Send' }))
      expect(await screen.findByText('Sakha is busy right now.')).toBeOnTheScreen()
      await tell('background')
      const asked = jest.mocked(session.conversation).mock.calls.length
      await act(async () => {
        jest.advanceTimersByTime(10 * 60_000)
      })
      expect(session.conversation).toHaveBeenCalledTimes(asked)
      session.answerLate()
      await tell('active')
      expect(await screen.findByText('Answered later')).toBeOnTheScreen()
    } finally {
      jest.useRealTimers()
    }
  })

  it('approves an action waiting for the person', async () => {
    const session = fakeSession(signedIn)
    session.askApproval()
    await openChat(session)
    expect(screen.getByText('Approve: forget fact')).toBeOnTheScreen()
    // The card says which fact, not its id.
    expect(screen.getByText('Fact: Sita: birthday 12 October')).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Approve forget fact' }))
    await waitFor(() => expect(session.decide).toHaveBeenCalledWith('c1', true))
    await waitFor(() => expect(screen.queryByText('Approve: forget fact')).toBeNull())
    expect(screen.getByText('Done.')).toBeOnTheScreen()
  })

  it('says so when an approved action failed, and decides once', async () => {
    const session = fakeSession(signedIn)
    session.askApproval()
    session.decidesAs('failed')
    await openChat(session)
    const approve = screen.getByRole('button', { name: 'Approve forget fact' })
    fireEvent.press(approve)
    fireEvent.press(approve)
    await waitFor(() =>
      expect(
        screen.getByText('Sakha tried and could not do that. Ask again if you still want it.'),
      ).toBeOnTheScreen(),
    )
    expect(session.decide).toHaveBeenCalledTimes(1)
  })
})

describe('Questions', () => {
  async function openChat(session: ReturnType<typeof fakeSession>) {
    render(<Home session={session} />)
    expect(await screen.findByText('Which meeting should I move?')).toBeOnTheScreen()
  }

  it('points from Today to what waits, and stops once it is answered', async () => {
    const session = fakeSession(signedIn)
    session.ask()
    await openToday(session)
    expect(await screen.findByText('1 question.')).toBeOnTheScreen()
    expect(
      screen.getByText('1 thing Sakha read from what you said and is not sure of.'),
    ).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Answer in Chat' }))
    expect(await screen.findByText('Which meeting should I move?')).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('radio', { name: 'The dentist on Tuesday' }))
    fireEvent.press(screen.getByRole('button', { name: 'Answer: Which meeting' }))
    expect(await screen.findByText('Done: The dentist on Tuesday.')).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: "Today's plan" }))
    expect(await screen.findByRole('button', { name: 'Check in Knowledge' })).toBeOnTheScreen()
    await waitFor(() => expect(screen.queryByText('1 question.')).toBeNull())
    fireEvent.press(screen.getByRole('button', { name: 'Check in Knowledge' }))
    expect(await screen.findByText('Is this right?')).toBeOnTheScreen()
  })

  it('puts a card off with Not now, until it comes back', async () => {
    const { session } = await openToday()
    const notNow = await screen.findByRole('button', { name: 'Not now: Runs on: Saturdays' })
    expect(screen.getByText(/^Confirmed, Sakha holds it as true\./)).toBeOnTheScreen()
    fireEvent.press(notNow)
    expect(await screen.findByText(/^Put off\. It comes back Sunday /)).toBeOnTheScreen()
    expect(session.later).toHaveBeenCalledWith('fact', 'f2')
    await waitFor(() => expect(screen.queryByText('Runs on: Saturdays')).toBeNull())
    expect(screen.queryByRole('button', { name: 'Check in Knowledge' })).toBeNull()
  })

  it('answers a question by picking one of the answers offered', async () => {
    const session = fakeSession(signedIn)
    session.ask()
    await openChat(session)
    const answer = screen.getByRole('button', { name: 'Answer: Which meeting' })
    expect(answer).toBeDisabled()
    fireEvent.press(screen.getByRole('radio', { name: 'The dentist on Tuesday' }))
    fireEvent.press(screen.getByRole('radio', { name: 'The review with Prakash' }))
    expect(screen.getByRole('radio', { name: 'The dentist on Tuesday' })).not.toBeChecked()
    fireEvent.press(answer)
    expect(await screen.findByText('Done: The review with Prakash.')).toBeOnTheScreen()
    expect(session.answer).toHaveBeenCalledWith('q1', ['The review with Prakash'], null, false)
    expect(screen.queryByText('Which meeting should I move?')).toBeNull()
  })

  it("takes the person's own words, and several answers when the question allows", async () => {
    const session = fakeSession(signedIn)
    session.ask(true)
    await openChat(session)
    fireEvent.press(screen.getByRole('checkbox', { name: 'The dentist on Tuesday' }))
    fireEvent.press(screen.getByRole('checkbox', { name: 'Something else' }))
    const answer = screen.getByRole('button', { name: 'Answer: Which meeting' })
    expect(answer).toBeDisabled() // nothing written yet
    fireEvent.changeText(
      screen.getByLabelText('Something else: Which meeting should I move?'),
      ' The call with Aama ',
    )
    fireEvent.press(answer)
    await waitFor(() =>
      expect(session.answer).toHaveBeenCalledWith(
        'q1',
        ['The dentist on Tuesday'],
        'The call with Aama',
        false,
      ),
    )
    expect(
      await screen.findByText('Done: The dentist on Tuesday, The call with Aama.'),
    ).toBeOnTheScreen()
  })

  it('skips a question without saying anything', async () => {
    const session = fakeSession(signedIn)
    session.ask()
    await openChat(session)
    fireEvent.press(screen.getByRole('button', { name: 'Skip: Which meeting' }))
    await waitFor(() => expect(session.answer).toHaveBeenCalledWith('q1', [], null, true))
    await waitFor(() => expect(screen.queryByText('Which meeting should I move?')).toBeNull())
  })
})

describe('Memory', () => {
  async function openMemory(session = fakeSession(signedIn)) {
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Open menu' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Knowledge' }))
    expect(await screen.findByText('What Sakha knows')).toBeOnTheScreen()
    return session
  }

  it('deletes the account only once "delete" is typed, and says when it could not', async () => {
    const session = fakeSession(signedIn)
    await openSettings(session)
    const remove = await screen.findByRole('button', { name: 'Delete my account' })
    expect(remove).toBeDisabled()
    fireEvent.changeText(screen.getByLabelText('Type delete to confirm'), ' Delete ')
    session.refuseDeletion()
    fireEvent.press(remove)
    expect(await screen.findByText('Sakha is busy. Try again in a moment.')).toBeOnTheScreen()
    expect(screen.getByRole('header', { name: 'Settings' })).toBeOnTheScreen() // still signed in
  })

  it('leaves for the sign-in screen once the account is deleted', async () => {
    const session = fakeSession(signedIn)
    await openSettings(session)
    fireEvent.changeText(await screen.findByLabelText('Type delete to confirm'), 'delete')
    fireEvent.press(screen.getByRole('button', { name: 'Delete my account' }))
    expect(
      await screen.findByText('Your account and everything Sakha knew about you are deleted.'),
    ).toBeOnTheScreen()
    expect(session.deleteAccount).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeOnTheScreen()
  })

  it('goes back to signing in when the API refuses the stored sign-in', async () => {
    const session = await openMemory()
    act(() => session.onSignedOut?.())
    expect(await screen.findByText('Signed out. Sign in again.')).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeOnTheScreen()
  })

  it('opens Today when Sakha cannot be asked whether the interview was done', async () => {
    const session = fakeSession(signedIn)
    jest.mocked(session.interview).mockRejectedValueOnce(new TypeError('Network request failed'))
    render(<Home session={session} />)
    expect(await screen.findByPlaceholderText('Ask Sakha')).toBeOnTheScreen()
  })

  it('lists facts by domain and asks about guesses', async () => {
    await openMemory()
    expect(screen.getByText('Is this right?')).toBeOnTheScreen()
    expect(screen.getByText('Work')).toBeOnTheScreen()
    expect(screen.getByText('Nepa Wholesale')).toBeOnTheScreen()
    expect(screen.getByRole('header', { name: 'Knowledge' })).toBeOnTheScreen()
  })

  it('lists days with their quotes and sensitive marker', async () => {
    const session = fakeSession(signedIn)
    session.keepDays([{ ...episode('e1', 'Visited Ama.'), sensitivity: 'high' }])
    await openMemory(session)
    expect(screen.getByText('Days Sakha kept')).toBeOnTheScreen()
    expect(screen.getByText('Visited Ama.')).toBeOnTheScreen()
    expect(screen.getByText('People: Ama')).toBeOnTheScreen()
    expect(screen.getByText('Places: Pokhara')).toBeOnTheScreen()
    expect(screen.getByText('Feeling: happy')).toBeOnTheScreen()
    expect(screen.getByText(/sensitive/)).toBeOnTheScreen()
  })

  it('asks for earlier days with the last day and id, then keeps them on refresh', async () => {
    const session = fakeSession(signedIn)
    session.keepDays(
      Array.from({ length: 101 }, (_, index) => episode(`e${index}`, `Quote ${index}`)),
    )
    await openMemory(session)
    expect(screen.getByText('Quote 0')).toBeOnTheScreen()
    expect(screen.queryByText('Quote 100')).toBeNull()
    fireEvent.press(screen.getByRole('button', { name: 'Show earlier days' }))
    expect(await screen.findByText('Quote 100')).toBeOnTheScreen()
    expect(session.episodes).toHaveBeenCalledWith(100, { day: '2026-10-12', id: 'e99' })
    fireEvent(screen.UNSAFE_getByType(RefreshControl), 'refresh')
    await waitFor(() => expect(session.episodes).toHaveBeenCalledWith(200, undefined))
    expect(screen.getByText('Quote 100')).toBeOnTheScreen()
  })

  it('corrects a day with the Android date picker and reloads it', async () => {
    const session = fakeSession(signedIn)
    session.keepDays([episode('e1', 'Visited Ama.')])
    await openMemory(session)
    fireEvent.press(screen.getByRole('button', { name: /Correct the day of .*Visited Ama/ }))
    fireEvent.press(screen.getByRole('button', { name: /Day for the day of .*Visited Ama/ }))
    const opened = jest.mocked(DateTimePickerAndroid.open).mock.calls.at(-1)?.[0]
    expect(opened).toMatchObject({ mode: 'date' })
    expect(opened?.maximumDate).toBeInstanceOf(Date)
    act(() => opened?.onValueChange?.({ type: 'set' } as never, new Date(2026, 9, 11, 12)))
    fireEvent.changeText(
      screen.getByLabelText(/People for the day of .*Visited Ama/),
      'Ama\n Sita \n',
    )
    fireEvent.changeText(
      screen.getByLabelText(/Places for the day of .*Visited Ama/),
      'Kathmandu\n',
    )
    fireEvent.changeText(screen.getByLabelText(/Feeling for the day of .*Visited Ama/), 'calm')
    fireEvent.press(screen.getByRole('button', { name: /Save the day of .*Visited Ama/ }))
    expect(await screen.findByText('Corrected.')).toBeOnTheScreen()
    expect(session.correctEpisode).toHaveBeenCalledWith('e1', {
      day: '2026-10-11',
      people: ['Ama', 'Sita'],
      places: ['Kathmandu'],
      feeling: 'calm',
    })
    expect(screen.getByText('Feeling: calm')).toBeOnTheScreen()
    expect(session.episodes).toHaveBeenCalledTimes(2)
  })

  it('deletes a day and shows a refused correction', async () => {
    const session = fakeSession(signedIn)
    session.keepDays([episode('e1', 'Visited Ama.'), episode('e2', 'Met Sita.')])
    await openMemory(session)
    fireEvent.press(screen.getByRole('button', { name: /Correct the day of .*Visited Ama/ }))
    jest
      .mocked(session.correctEpisode)
      .mockRejectedValueOnce(new Error('That day cannot be changed.'))
    fireEvent.press(screen.getByRole('button', { name: /Save the day of .*Visited Ama/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('That day cannot be changed.')
    expect(screen.getByLabelText(/Feeling for the day of .*Visited Ama/)).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: /Cancel the day of .*Visited Ama/ }))
    fireEvent.press(screen.getByRole('button', { name: /Delete the day of .*Visited Ama/ }))
    expect(await screen.findByText('Deleted. Sakha no longer keeps that day.')).toBeOnTheScreen()
    expect(session.deleteEpisode).toHaveBeenCalledWith('e1')
    expect(screen.queryByText('Visited Ama.')).toBeNull()
    expect(screen.getByText('Met Sita.')).toBeOnTheScreen()
  })

  it('says what Sakha can see and what it does not look at', async () => {
    await openMemory()
    expect(screen.getByText('What Sakha can see')).toBeOnTheScreen()
    expect(screen.getByText('Goals and projects: You told me')).toBeOnTheScreen()
    expect(screen.getByText('Money: Not seen')).toBeOnTheScreen()
    expect(screen.getByText(/I do not see your bank, wallet or card/)).toBeOnTheScreen()
  })

  it('confirms a guess', async () => {
    const session = await openMemory()
    fireEvent.press(screen.getByRole('button', { name: 'Confirm Runs on' }))
    expect(await screen.findByText('Confirmed.')).toBeOnTheScreen()
    expect(session.confirm).toHaveBeenCalledWith('f2', false)
    expect(screen.queryByText('Is this right?')).toBeNull()
  })

  it('shows a health fact in full before it is kept', async () => {
    const knee = { ...fact('f3', 'knee problem', 'pending'), subject: 'Ama', domain: 'health' }
    const session = fakeSession(signedIn, {
      knowledge: jest.fn(() => Promise.resolve({ groups: [], to_confirm: [knee] })),
    })
    await openMemory(session)
    fireEvent.press(screen.getByRole('button', { name: 'Confirm Ama runs on' }))
    expect(session.confirm).not.toHaveBeenCalled()
    expect(screen.getByText(/Keep this as true\?/)).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Keep this' }))
    expect(await screen.findByText('Confirmed.')).toBeOnTheScreen()
    expect(session.confirm).toHaveBeenCalledWith('f3', true)
  })

  it('shows what the drawer search finds, and nothing found, until it is cleared', async () => {
    const knee = { ...fact('f3', 'knee problem'), subject: 'Ama', domain: 'health' }
    const session = fakeSession(signedIn, {
      searchKnowledge: jest.fn((q: string) => Promise.resolve(q === 'knee' ? [knee] : [])),
    })
    render(<Home session={session} />)
    const searchFor = async (words: string) => {
      fireEvent.press(await screen.findByRole('button', { name: 'Open menu' }))
      const box = await screen.findByLabelText('Search knowledge')
      // The search's answer lands inside act, as a person sees it once it is back.
      fireEvent.changeText(box, words)
      await act(async () => {
        fireEvent(box, 'submitEditing')
      })
    }

    await searchFor('knee')
    expect(await screen.findByText('Search: “knee”')).toBeOnTheScreen()
    expect(session.searchKnowledge).toHaveBeenCalledWith('knee')
    expect(screen.getAllByText('knee problem').length).toBeGreaterThan(0)

    fireEvent.press(screen.getByRole('button', { name: 'Clear search' }))
    await waitFor(() => expect(screen.queryByText('Search: “knee”')).toBeNull())

    fireEvent.press(screen.getByRole('button', { name: 'Back to chat' }))
    await searchFor('trekking')
    expect(await screen.findByText('Nothing Sakha knows matches “trekking”.')).toBeOnTheScreen()
  })

  it('shows the rest of a domain past its first page', async () => {
    const more = [fact('f5', 'Pokhara Traders'), fact('f6', 'Lalitpur Co-op')]
    const session = fakeSession(signedIn, {
      knowledge: jest.fn(() =>
        Promise.resolve({
          groups: [{ domain: 'work', facts: [fact('f1', 'Nepa Wholesale')], total: 3 }],
          to_confirm: [],
        }),
      ),
      factsIn: jest.fn((_domain: string, _offset: number) => Promise.resolve(more)),
    })
    await openMemory(session)
    expect(screen.queryByText('Pokhara Traders')).toBeNull()
    fireEvent.press(screen.getByRole('button', { name: 'Show all 3' }))
    expect(await screen.findByText('Pokhara Traders')).toBeOnTheScreen()
    expect(screen.getByText('Lalitpur Co-op')).toBeOnTheScreen()
    expect(session.factsIn).toHaveBeenCalledWith('work', 1)
    expect(screen.queryByRole('button', { name: 'Show all 3' })).toBeNull()
  })

  it('puts a value against what Sakha holds beside it', async () => {
    const butwal = { ...fact('f4', 'Butwal', 'conflict'), replaces: 'Pokhara' }
    const session = fakeSession(signedIn, {
      knowledge: jest.fn(() => Promise.resolve({ groups: [], to_confirm: [butwal] })),
    })
    await openMemory(session)
    expect(screen.getByText(/Instead of: Pokhara/)).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Keep Pokhara' }))
    expect(await screen.findByText('Kept Pokhara.')).toBeOnTheScreen()
    expect(session.deleteFact).toHaveBeenCalledWith('f4')
    expect(screen.getByRole('button', { name: 'Confirm Runs on' })).toHaveTextContent('Keep new')
  })

  it('shows the words a fact came from', async () => {
    await openMemory()
    fireEvent.press(screen.getByRole('button', { name: 'Why Works at' }))
    expect(await screen.findByText('Why Sakha knows this')).toBeOnTheScreen()
    expect(screen.getByText('I started at Nepa Wholesale in June')).toBeOnTheScreen()
    expect(screen.getByText(/\(android\)$/)).toBeOnTheScreen()
    expect(screen.getByText(/Learned by Sakha$/)).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByText('Why Sakha knows this')).toBeNull()
  })

  it('corrects a fact in place', async () => {
    const session = await openMemory()
    fireEvent.press(screen.getByRole('button', { name: 'Correct Works at' }))
    fireEvent.changeText(screen.getByLabelText('Correct Works at'), 'Nepa Retail')
    fireEvent.press(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Corrected.')).toBeOnTheScreen()
    expect(session.correct).toHaveBeenCalledWith('f1', 'Nepa Retail')
    expect(screen.getByText('Nepa Retail')).toBeOnTheScreen()
  })

  it('deletes a fact, and closes its why card', async () => {
    const session = await openMemory()
    fireEvent.press(screen.getByRole('button', { name: 'Why Works at' }))
    await screen.findByText('Why Sakha knows this')
    fireEvent.press(screen.getByRole('button', { name: 'Delete Works at' }))
    expect(await screen.findByText('Deleted. Sakha no longer knows that.')).toBeOnTheScreen()
    expect(session.deleteFact).toHaveBeenCalledWith('f1')
    expect(screen.queryByText('Nepa Wholesale')).toBeNull()
    expect(screen.queryByText('Why Sakha knows this')).toBeNull()
  })
})

describe('Memory, what Sakha did and its pages', () => {
  it('lists actions and opens a compiled page', async () => {
    render(<Home session={fakeSession(signedIn)} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Open menu' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Knowledge' }))
    expect(await screen.findByText('Calendar for')).toBeOnTheScreen()
    expect(screen.getByText(/^Allowed, /)).toBeOnTheScreen()
    expect(screen.queryByText(/works at Nepa Wholesale$/)).toBeNull()
    fireEvent.press(screen.getByRole('button', { name: 'About you' }))
    expect(screen.getByText(/works at Nepa Wholesale$/)).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'About you' }))
    expect(screen.queryByText(/works at Nepa Wholesale$/)).toBeNull()
  })

  it('exports JSON and Markdown using the web file names and content types', async () => {
    const session = fakeSession(signedIn)
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Open menu' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Knowledge' }))
    expect(await screen.findByText('Take your data')).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'JSON' }))
    await waitFor(() =>
      expect(session.shareDownload).toHaveBeenCalledWith(
        '/v1/export',
        'sakha-export.json',
        'application/json',
      ),
    )
    fireEvent.press(screen.getByRole('button', { name: 'Markdown' }))
    await waitFor(() =>
      expect(session.shareDownload).toHaveBeenCalledWith(
        '/v1/export?format=markdown',
        'sakha-export.md',
        'text/markdown',
      ),
    )
  })

  it('disables export while sharing and shows a refused export detail', async () => {
    let refuse: (reason: Error) => void = () => {}
    const session = fakeSession(signedIn, {
      shareDownload: jest.fn(
        () =>
          new Promise<void>((_resolve, reject) => {
            refuse = reject
          }),
      ),
    })
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Open menu' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Knowledge' }))
    fireEvent.press(await screen.findByRole('button', { name: 'JSON' }))
    expect(screen.getByRole('button', { name: 'Downloading JSON' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Markdown' })).toBeDisabled()
    await act(async () => refuse(new Error('Export is unavailable.')))
    expect(await screen.findByRole('alert')).toHaveTextContent('Export is unavailable.')
    expect(screen.getByRole('button', { name: 'JSON' })).not.toBeDisabled()
  })
})

describe('Settings', () => {
  it('changes the device theme immediately and restores it after a remount', async () => {
    const saved = new Map<string, string>()
    const store = {
      get: jest.fn((key: string) => Promise.resolve(saved.get(key) ?? null)),
      set: jest.fn((key: string, value: string) => {
        saved.set(key, value)
        return Promise.resolve()
      }),
      remove: jest.fn((key: string) => {
        saved.delete(key)
        return Promise.resolve()
      }),
    }
    const session = fakeSession(signedIn)
    const app = () => (
      <ThemeProvider store={store}>
        <Home session={session} />
      </ThemeProvider>
    )
    const first = render(app())
    fireEvent.press(await screen.findByRole('button', { name: 'Open menu' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Settings' }))
    const dark = screen.getByRole('radio', { name: 'Dark' })
    expect(dark.props.style).toEqual(expect.objectContaining({ minHeight: 44 }))
    fireEvent.press(dark)
    expect(dark.props.accessibilityState).toEqual({ checked: true })
    await waitFor(() => expect(store.set).toHaveBeenCalledWith('pa-sakha-theme', 'dark'))
    expect(screen.getByRole('radio', { name: 'Light' }).props.accessibilityState).toEqual({
      checked: false,
    })
    first.unmount()

    render(app())
    fireEvent.press(await screen.findByRole('button', { name: 'Open menu' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Settings' }))
    expect(screen.getByRole('radio', { name: 'Dark' }).props.accessibilityState).toEqual({
      checked: true,
    })
    fireEvent.press(screen.getByRole('radio', { name: 'Match my device' }))
    await waitFor(() => expect(store.remove).toHaveBeenCalledWith('pa-sakha-theme'))
    expect(session.saveSettings).not.toHaveBeenCalled()
  })

  it('lists security events and break-glass reads in the web order', async () => {
    const session = fakeSession(signedIn)
    session.showSecurity({
      rotations: [
        { at: '2026-10-19T09:00:00Z', finished: true },
        { at: '2026-10-18T09:00:00Z', finished: false },
      ],
    })
    session.showSharing({
      sharing_until: null,
      captures: 0,
      reads: [{ at: '2026-10-17T09:00:00Z', operator: 'Asha', reason: 'Bad answer' }],
      reports: [],
      report_reads: [],
    })
    await openSettings(session)
    expect(
      await screen.findByText('Your content was sealed again under a new key.'),
    ).toBeOnTheScreen()
    expect(
      screen.getByText('Your content is being sealed again under a new key.'),
    ).toBeOnTheScreen()
    expect(await screen.findByText('Read by Asha: Bad answer')).toBeOnTheScreen()
    expect(session.securityLog).toHaveBeenCalledTimes(1)
    expect(session.debugSharing).toHaveBeenCalledTimes(1)
  })

  it('sends a note to the team and says who reads it', async () => {
    const session = fakeSession(signedIn)
    await openSettings(session)
    expect(await screen.findByText(/Sakha never sees this/)).toBeOnTheScreen()
    expect(screen.getByText(/call 1166/)).toBeOnTheScreen()
    const send = screen.getByRole('button', { name: 'Send to the team' })
    expect(send).toBeDisabled()
    fireEvent.changeText(screen.getByLabelText('Your note for the team'), 'The plan came twice')
    fireEvent.press(screen.getByRole('button', { name: 'Send to the team' }))
    await waitFor(() => expect(session.tellTheTeam).toHaveBeenCalledWith('The plan came twice'))
    expect(await screen.findByText('Sent to the team. Thank you.')).toBeOnTheScreen()
    expect(screen.getByLabelText('Your note for the team').props.value).toBe('')

    jest.mocked(session.tellTheTeam).mockResolvedValueOnce(429)
    fireEvent.changeText(screen.getByLabelText('Your note for the team'), 'Again')
    fireEvent.press(screen.getByRole('button', { name: 'Send to the team' }))
    expect(
      await screen.findByText('You have sent 10 notes today. Send more tomorrow.'),
    ).toBeOnTheScreen()
  })

  it('shows the web security empty words', async () => {
    const session = fakeSession(signedIn)
    await openSettings(session)
    expect(
      await screen.findByText(
        'What you tell Sakha is sealed with a key of your own. If that key is ever changed, it is listed here. It has not been.',
      ),
    ).toBeOnTheScreen()
  })

  it('reveals older access records on request', async () => {
    const session = fakeSession(signedIn)
    session.showSharing({
      sharing_until: null,
      captures: 0,
      reads: Array.from({ length: 21 }, (_, index) => ({
        at: new Date(Date.UTC(2026, 9, 20, 0, index)).toISOString(),
        operator: 'Asha',
        reason: `Review ${index + 1}`,
      })),
      reports: [],
      report_reads: [],
    })
    await openSettings(session)
    expect(await screen.findByText('Read by Asha: Review 1')).toBeOnTheScreen()
    expect(screen.queryByText('Read by Asha: Review 21')).toBeNull()
    fireEvent.press(screen.getByRole('button', { name: 'Show more access records' }))
    expect(screen.getByText('Read by Asha: Review 21')).toBeOnTheScreen()
  })

  it('lists reported replies and report reads, then withdraws a report', async () => {
    const session = fakeSession(signedIn)
    session.showSharing({
      sharing_until: null,
      captures: 0,
      reads: [],
      reports: [
        {
          id: 'r1',
          message_id: 'a1',
          reason: 'unsafe',
          at: '2026-10-20T09:00:00Z',
          crisis: true,
          read: false,
        },
        {
          id: 'r2',
          message_id: 'a2',
          reason: 'wrong',
          at: '2026-10-21T09:00:00Z',
          crisis: false,
          read: true,
        },
      ],
      report_reads: [
        { report_id: 'r2', operator: 'Asha', reason: 'Check answer', at: '2026-10-22T09:00:00Z' },
      ],
    })
    await openSettings(session)
    expect(await screen.findByText(/Unsafe - .*never readable/)).toBeOnTheScreen()
    expect(screen.getByText(/Wrong - .*read by the team/)).toBeOnTheScreen()
    expect(screen.getByText(/Report read by Asha: Check answer/)).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: /Withdraw Unsafe/ }))
    await waitFor(() => expect(session.withdrawReplyReport).toHaveBeenCalledWith('a1'))
    expect(screen.queryByText(/never readable/)).toBeNull()
  })

  it('puts the voice switch back and says so when the phone cannot keep the setting', async () => {
    const write = jest
      .spyOn(devicePlatform.vault, 'set')
      .mockRejectedValueOnce(new Error('keystore locked'))
    await openSettings()
    const toggle = await screen.findByLabelText('Send voice as you speak')
    expect(toggle).toHaveProp('value', true) // on unless this phone turns it off
    fireEvent(toggle, 'valueChange', false)
    expect(await screen.findByText(/could not be saved on this phone/)).toBeOnTheScreen()
    expect(screen.getByLabelText('Send voice as you speak')).toHaveProp('value', true)
    write.mockRestore()
  })

  it('keeps the interrupt switch on this phone, off until turned on (A-96)', async () => {
    const write = jest.spyOn(devicePlatform.vault, 'set')
    await openSettings()
    const toggle = await screen.findByLabelText('Interrupt by talking')
    expect(toggle).toHaveProp('value', false)
    fireEvent(toggle, 'valueChange', true)
    await waitFor(() => expect(write).toHaveBeenCalledWith('pa-sakha-barge', 'on'))
    expect(screen.getByLabelText('Interrupt by talking')).toHaveProp('value', true)
    write.mockRestore()
  })

  it('starts and stops debug sharing with explicit buttons', async () => {
    const session = fakeSession(signedIn)
    await openSettings(session)
    fireEvent.press(await screen.findByRole('button', { name: 'Share for 7 days' }))
    await waitFor(() => expect(session.shareForDebugging).toHaveBeenCalledTimes(1))
    expect(await screen.findByText(/Sharing until .*0 conversation turns kept\./)).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Stop sharing and delete' }))
    await waitFor(() => expect(session.stopDebugSharing).toHaveBeenCalledTimes(1))
    expect(await screen.findByRole('button', { name: 'Share for 7 days' })).toBeOnTheScreen()
  })

  it('keeps the previous sharing state when the API refuses a change', async () => {
    const session = fakeSession(signedIn, {
      shareForDebugging: jest.fn(() => Promise.reject(new Error('Sakha refused that (422).'))),
    })
    await openSettings(session)
    fireEvent.press(await screen.findByRole('button', { name: 'Share for 7 days' }))
    expect(await screen.findByText('Sakha refused that (422).')).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Share for 7 days' })).toBeOnTheScreen()
    expect(screen.queryByRole('button', { name: 'Stop sharing and delete' })).toBeNull()
  })

  it('shows calendar status and last sync, then refreshes after returning to the foreground', async () => {
    const listeners: ((state: AppStateStatus) => void)[] = []
    jest.mocked(AppState.addEventListener).mockImplementation((_type, listener) => {
      listeners.push(listener as (state: AppStateStatus) => void)
      return { remove: jest.fn() }
    })
    const session = fakeSession(signedIn)
    session.showCalendar({
      provider: 'google_calendar',
      status: 'connected',
      synced_at: '2026-10-20T09:00:00Z',
    })
    await openSettings(session)
    expect(await screen.findByText('Google Calendar connected')).toBeOnTheScreen()
    expect(screen.getByText(/^Last updated /)).toBeOnTheScreen()
    session.showCalendar({ provider: 'google_calendar', status: 'broken', synced_at: null })
    await act(async () => {
      for (const listener of listeners) listener('active')
    })
    expect(await screen.findByText('Google Calendar needs reconnecting')).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Reconnect Google Calendar' })).toBeOnTheScreen()
    expect(session.calendarStatus).toHaveBeenCalledTimes(2)
  })

  it('opens the browser to connect, and asks twice before disconnecting', async () => {
    const session = fakeSession(signedIn)
    await openSettings(session)
    fireEvent.press(await screen.findByRole('button', { name: 'Connect Google Calendar' }))
    await waitFor(() => expect(session.connectCalendar).toHaveBeenCalledTimes(1))
    expect(screen.getByText('When Google is done, come back to Sakha.')).toBeOnTheScreen()
    session.showCalendar({ provider: 'google_calendar', status: 'connected', synced_at: null })
    fireEvent.press(screen.getByRole('button', { name: 'Connect Google Calendar' }))
    const disconnect = await screen.findByRole('button', { name: 'Disconnect Google Calendar' })
    fireEvent.press(disconnect)
    expect(session.disconnectCalendar).not.toHaveBeenCalled()
    fireEvent.press(screen.getByRole('button', { name: 'Tap again to disconnect' }))
    await waitFor(() => expect(session.disconnectCalendar).toHaveBeenCalledTimes(1))
    expect(await screen.findByText('Google Calendar not connected')).toBeOnTheScreen()
  })

  it('shows a refused calendar call', async () => {
    const session = fakeSession(signedIn, {
      disconnectCalendar: jest.fn(() => Promise.reject(new Error('Sakha refused that (422).'))),
    })
    session.showCalendar({ provider: 'google_calendar', status: 'connected', synced_at: null })
    await openSettings(session)
    fireEvent.press(await screen.findByRole('button', { name: 'Disconnect Google Calendar' }))
    fireEvent.press(screen.getByRole('button', { name: 'Tap again to disconnect' }))
    expect(await screen.findByText('Sakha refused that (422).')).toBeOnTheScreen()
    expect(screen.getByText('Google Calendar connected')).toBeOnTheScreen()
  })

  it('shows why a calendar finish was refused on this account', async () => {
    const reason =
      'This calendar request could not be finished for this account. It may belong to another account or have expired. Start again from this phone.'
    const session = fakeSession(signedIn, {
      connectCalendar: jest.fn(() => Promise.reject(new Error(reason))),
    })
    await openSettings(session)
    fireEvent.press(await screen.findByRole('button', { name: 'Connect Google Calendar' }))
    expect(await screen.findByText(reason)).toBeOnTheScreen()
    expect(screen.getByText('Google Calendar not connected')).toBeOnTheScreen()
  })

  it('opens the fourth tab with saved values, then sends a changed time and day', async () => {
    const session = fakeSession(signedIn)
    await openSettings(session)
    const morning = await screen.findByRole('button', { name: 'Morning plan 06:30' })
    expect(screen.getByRole('radio', { name: 'Sunday' }).props.accessibilityState).toEqual({
      checked: true,
      disabled: false,
    })
    expect(screen.getByText('Asia/Kathmandu')).toBeOnTheScreen()
    fireEvent.press(morning)
    const opened = jest.mocked(DateTimePickerAndroid.open).mock.calls.at(-1)?.[0]
    expect(opened).toMatchObject({ mode: 'time', is24Hour: true })
    act(() => opened?.onValueChange?.({ type: 'set' } as never, new Date(2026, 0, 1, 8, 15)))
    fireEvent.press(screen.getByRole('radio', { name: 'Wednesday' }))
    fireEvent.press(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(session.saveSettings).toHaveBeenCalledWith(
        expect.objectContaining({ morning_at: '08:15', weekly_day: 2, muted: [] }),
      ),
    )
    expect(await screen.findByText('Saved.')).toBeOnTheScreen()
  })

  it('reschedules local notifications from saved settings and current items', async () => {
    const notifier = {
      sync: jest.fn(() => Promise.resolve()),
      clear: jest.fn(() => Promise.resolve()),
    }
    const session = fakeSession(signedIn)
    await openToday(session, { notifier })
    await waitFor(() => expect(notifier.sync).toHaveBeenCalledTimes(1))
    fireEvent.press(screen.getByRole('button', { name: 'Back to chat' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Open menu' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Settings' }))
    await screen.findByRole('button', { name: 'Morning plan 06:30' })
    fireEvent.press(screen.getByRole('button', { name: 'More nudges' }))
    fireEvent.press(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Saved.')).toBeOnTheScreen()
    expect(notifier.sync).toHaveBeenCalledTimes(2)
    expect(notifier.sync).toHaveBeenLastCalledWith(
      expect.objectContaining({ nudge_budget: 4 }),
      expect.arrayContaining([expect.objectContaining({ id: 'i1' })]),
    )
  })

  it('asks for alarms on the minute and sets the reminders again once they are allowed', async () => {
    const listeners: ((state: AppStateStatus) => void)[] = []
    jest.mocked(AppState.addEventListener).mockImplementation((_type, listener) => {
      listeners.push(listener as (state: AppStateStatus) => void)
      return { remove: jest.fn() }
    })
    let exact = false
    const notifier = {
      sync: jest.fn(() => Promise.resolve()),
      clear: jest.fn(() => Promise.resolve()),
      onTime: jest.fn(() => ({ exact, background: false })),
      askExact: jest.fn(),
      openSettings: jest.fn(() => Promise.resolve()),
    }
    render(<Home session={fakeSession(signedIn)} initialScreen="settings" notifier={notifier} />)
    await screen.findByRole('button', { name: 'Morning plan 06:30' })
    expect(screen.getByText(/can ring up to an hour late/)).toBeOnTheScreen()
    expect(screen.getByText(/may stop Sakha in the background/)).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Allow alarms and reminders' }))
    expect(notifier.askExact).toHaveBeenCalledTimes(1)
    fireEvent.press(screen.getByRole('button', { name: "Open Sakha's app settings" }))
    expect(notifier.openSettings).toHaveBeenCalledTimes(1)
    const synced = notifier.sync.mock.calls.length
    exact = true
    await act(async () => {
      for (const listener of listeners) listener('active')
    })
    expect(await screen.findByText('Reminders ring on the minute.')).toBeOnTheScreen()
    expect(screen.queryByRole('button', { name: 'Allow alarms and reminders' })).toBeNull()
    await waitFor(() => expect(notifier.sync).toHaveBeenCalledTimes(synced + 1))
  })

  it('shows nothing about alarms where the phone has nothing to ask', async () => {
    const notifier = {
      sync: jest.fn(() => Promise.resolve()),
      clear: jest.fn(() => Promise.resolve()),
    }
    render(<Home session={fakeSession(signedIn)} initialScreen="settings" notifier={notifier} />)
    await screen.findByRole('button', { name: 'Morning plan 06:30' })
    expect(screen.queryByText('Reminders on time')).toBeNull()
  })

  it('shows a refused save and keeps the edits', async () => {
    const session = fakeSession(signedIn, {
      saveSettings: jest.fn(() => Promise.reject(new Error('Sakha refused that (422).'))),
    })
    await openSettings(session)
    await screen.findByRole('button', { name: 'Morning plan 06:30' })
    fireEvent.press(screen.getByRole('radio', { name: 'Tuesday' }))
    fireEvent.press(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Sakha refused that (422).')).toBeOnTheScreen()
    expect(screen.getByRole('radio', { name: 'Tuesday' }).props.accessibilityState).toEqual({
      checked: true,
      disabled: false,
    })
    expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  })

  it('keeps edits made before settings finish loading', async () => {
    let finish: ((settings: Schemas['SettingsIn']) => void) | undefined
    const session = fakeSession(signedIn, {
      settings: jest.fn(
        () =>
          new Promise<Schemas['SettingsIn']>((resolve) => {
            finish = resolve
          }),
      ),
    })
    await openSettings(session)
    fireEvent.press(screen.getByRole('radio', { name: 'Tuesday' }))
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
    await act(async () =>
      finish?.({ timezone: 'Asia/Kathmandu', morning_at: '06:30:00', weekly_day: 6 }),
    )
    expect(screen.getByRole('radio', { name: 'Tuesday' }).props.accessibilityState).toEqual({
      checked: true,
      disabled: false,
    })
    expect(screen.getByRole('button', { name: 'Morning plan 06:30' })).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(session.saveSettings).toHaveBeenCalledWith(
        expect.objectContaining({
          timezone: 'Asia/Kathmandu',
          morning_at: '06:30:00',
          weekly_day: 1,
        }),
      ),
    )
  })
})

describe('notifications', () => {
  it('schedules from the settings and items after Today loads, and clears on sign-out', async () => {
    const notifier = {
      sync: jest.fn(() => Promise.resolve()),
      clear: jest.fn(() => Promise.resolve()),
    }
    const session = fakeSession(signedIn)
    await openToday(session, { notifier })
    await waitFor(() => expect(notifier.sync).toHaveBeenCalled())
    const [settings, items] = notifier.sync.mock.calls[0] as unknown as [
      { rituals_on: boolean },
      { id: string }[],
    ]
    expect(settings.rituals_on).toBe(true)
    expect(items.map((i) => i.id)).toEqual(['i1', 'i2'])
    fireEvent.press(screen.getByRole('button', { name: 'Sign out' }))
    await screen.findByRole('button', { name: 'Sign in' })
    expect(notifier.clear).toHaveBeenCalledTimes(1)
  })

  it('still shows Today when scheduling fails', async () => {
    const notifier = {
      sync: jest.fn(() => Promise.reject(new Error('permission refused'))),
      clear: jest.fn(() => Promise.resolve()),
    }
    await openToday(fakeSession(signedIn), { notifier })
    expect(await screen.findByText('Morning plan')).toBeOnTheScreen()
    await waitFor(() => expect(notifier.sync).toHaveBeenCalled())
    expect(screen.queryByText('permission refused')).toBeNull()
  })
})

describe('coming back to the app', () => {
  it('reloads Today, so an item done from a notification leaves the list', async () => {
    const listeners: ((state: AppStateStatus) => void)[] = []
    jest.mocked(AppState.addEventListener).mockImplementation((_type, listener) => {
      listeners.push(listener as (state: AppStateStatus) => void)
      return { remove: jest.fn() }
    })
    const { session } = await openToday()
    expect(await screen.findByRole('button', { name: 'Done: Pay rent' })).toBeOnTheScreen()
    await session.act('i1', 'done') // what the notification's Done button does
    await act(async () => {
      for (const listener of listeners) listener('active')
    })
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Done: Pay rent' })).toBeNull())
  })
})

/** A stand-in for the native module: `arrive` is a share or a tile tap. */
function fakeInbox() {
  let waiting: Incoming | null = null
  let notify = () => {}
  const inbox: Inbox = {
    take: jest.fn(() => {
      const next = waiting
      waiting = null
      return next
    }),
    listen: (onArrival) => {
      notify = onArrival
      return () => {}
    },
  }
  const arrive = (next: Incoming) =>
    act(async () => {
      waiting = next
      notify()
    })
  return { inbox, arrive }
}

describe('quick capture from outside the app', () => {
  it('puts shared text in the box for the person to check, and sends nothing', async () => {
    const { inbox, arrive } = fakeInbox()
    const { session } = await openToday(fakeSession(signedIn), { inbox })
    const box = await screen.findByLabelText('Capture')
    fireEvent.changeText(box, 'buy milk')
    await arrive({ text: 'Dentist on Friday at 10' })
    expect(screen.getByLabelText('Capture').props.value).toBe('buy milk\nDentist on Friday at 10')
    expect(
      screen.getByText('Shared from another app. Check it, then press Send.'),
    ).toBeOnTheScreen()
    expect(session.capture).not.toHaveBeenCalled()
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    await screen.findByText('Sorted 1 item.')
    expect(session.capture).toHaveBeenCalledWith('buy milk\nDentist on Friday at 10')
  })

  it('goes back to Today when a share arrives on the Memory tab', async () => {
    const { inbox, arrive } = fakeInbox()
    await openToday(fakeSession(signedIn), { inbox })
    await screen.findByText('Morning plan')
    fireEvent.press(screen.getByRole('button', { name: 'Back to chat' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Open menu' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Knowledge' }))
    await screen.findByText('Calendar for')
    await arrive({ text: 'Call the bank' })
    expect(await screen.findByText('Morning plan')).toBeOnTheScreen()
    expect(screen.getByLabelText('Capture')).toHaveProp('value', 'Call the bank')
  })

  it('keeps a share that arrives before sign-in until Today is open', async () => {
    const { inbox, arrive } = fakeInbox()
    const session = fakeSession({ signedIn: false, adult: false })
    render(<Home session={session} inbox={inbox} />)
    await screen.findByRole('button', { name: 'Sign in' })
    await arrive({ text: 'Pay the electricity bill' })
    expect(inbox.take).not.toHaveBeenCalled()
    fireEvent.press(screen.getByRole('button', { name: 'Sign in' }))
    fireEvent(await screen.findByLabelText('I am 18 or older'), 'valueChange', true)
    fireEvent(screen.getByLabelText(NOTICE), 'valueChange', true)
    fireEvent.press(screen.getByRole('button', { name: 'Continue' }))
    await waitFor(() =>
      expect(screen.getByLabelText('Capture')).toHaveProp('value', 'Pay the electricity bill'),
    )
  })

  it('opens Today from the quick settings tile with the box empty', async () => {
    const { inbox, arrive } = fakeInbox()
    await openToday(fakeSession(signedIn), { inbox })
    await screen.findByLabelText('Capture')
    await arrive({ capture: true })
    expect(screen.getByLabelText('Capture').props.value).toBe('')
    expect(screen.queryByText(/Shared from another app/)).toBeNull()
  })
})

describe('onboarding', () => {
  it('asks the questions once, then shows Today', async () => {
    const session = fakeSession(signedIn)
    session.notOnboarded()
    render(<Home session={session} />)
    expect(await screen.findByText('Getting to know you')).toBeOnTheScreen()
    // Before the first answer, who reads what they say (A-92).
    expect(screen.getByText('Who reads what you tell Sakha')).toBeOnTheScreen()
    expect(screen.getByText(/people at Google may read it/)).toBeOnTheScreen()
    const make = screen.getByRole('button', { name: 'Make my first plan' })
    expect(make).toBeDisabled() // a name is required
    fireEvent.changeText(screen.getByLabelText('What should I call you?'), ' Sita ')
    fireEvent.changeText(screen.getByLabelText('What matters most this month?'), 'thesis\n\nrent\n')
    fireEvent.press(screen.getByRole('radio', { name: 'Detailed' }))
    const picker = jest.mocked(DateTimePickerAndroid.open)
    fireEvent.press(screen.getByRole('button', { name: /morning plan\? 07:30$/ }))
    const opened = picker.mock.calls[0]?.[0]
    act(() => opened?.onValueChange?.({} as never, new Date(2026, 0, 1, 6, 45)))
    expect(screen.getByRole('button', { name: /morning plan\? 06:45$/ })).toBeOnTheScreen()
    fireEvent.press(make)
    expect(await screen.findByText('You are set up')).toBeOnTheScreen()
    expect(session.onboard).toHaveBeenCalledWith(
      expect.objectContaining({
        name: 'Sita',
        morning_at: '06:45',
        evening_at: '21:00',
        goals: ['thesis', 'rent'],
        style: 'detailed',
        weekly_day: 'Sunday',
      }),
    )
    fireEvent.press(screen.getByRole('button', { name: "See today's plan" }))
    expect(await screen.findByText('Morning plan')).toBeOnTheScreen()
  })

  it('sends someone in crisis back to the questions, not on to a plan', async () => {
    const session = fakeSession(signedIn, {
      onboard: jest.fn(() =>
        Promise.resolve({
          crisis: true,
          facts: 0,
          first_plan: null,
          message: 'You are not alone.',
        }),
      ),
    })
    session.notOnboarded()
    render(<Home session={session} />)
    fireEvent.changeText(await screen.findByLabelText('What should I call you?'), 'Sita')
    fireEvent.press(screen.getByRole('button', { name: 'Make my first plan' }))
    expect(await screen.findByText('Before anything else')).toBeOnTheScreen()
    expect(screen.queryByRole('button', { name: "See today's plan" })).toBeNull()
    fireEvent.press(screen.getByRole('button', { name: 'Back to the questions' }))
    expect(await screen.findByText('Getting to know you')).toBeOnTheScreen()
  })
})

it('says a person is set up even when today already had a plan (no new first plan)', async () => {
  const session = fakeSession(signedIn, {
    onboard: jest.fn(() =>
      Promise.resolve({ crisis: false, facts: 1, first_plan: null, message: 'Thanks, Sita.' }),
    ),
  })
  session.notOnboarded()
  render(<Home session={session} />)
  fireEvent.changeText(await screen.findByLabelText('What should I call you?'), 'Sita')
  fireEvent.press(screen.getByRole('button', { name: 'Make my first plan' }))
  expect(await screen.findByText('You are set up')).toBeOnTheScreen()
  expect(screen.getByRole('button', { name: "See today's plan" })).toBeOnTheScreen()
})

describe('A29 Chat layout and shell', () => {
  it('opens to chat home with no bottom bar and microphone idle even when permission is allowed', async () => {
    const session = fakeSession(signedIn)
    render(<Home session={session} />)

    // Chat is home
    expect(await screen.findByPlaceholderText('Ask Sakha')).toBeOnTheScreen()

    // No bottom tab bar
    expect(screen.queryByRole('tablist')).toBeNull()

    // Top bar has drawer toggle, "Sakha", and Today calendar icon
    expect(screen.getByRole('button', { name: 'Open menu' })).toBeOnTheScreen()
    expect(screen.getByText('Sakha')).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: "Today's plan" })).toBeOnTheScreen()

    // Microphone is completely idle, not recording
    expect(screen.getByRole('button', { name: 'Live' })).toBeOnTheScreen()
    expect(screen.queryByLabelText('Live voice mode')).toBeNull()
  })

  it('opens drawer with search, places and account row, and navigates to screens with back arrow', async () => {
    const session = fakeSession(signedIn)
    render(<Home session={session} />)

    // Open drawer
    fireEvent.press(await screen.findByRole('button', { name: 'Open menu' }))
    expect(await screen.findByPlaceholderText('Search knowledge...')).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Chat' })).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Today' })).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Knowledge' })).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Documents' })).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Connections' })).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Account and settings' })).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Settings' })).toBeOnTheScreen()

    // Navigate to Documents
    fireEvent.press(screen.getByRole('button', { name: 'Documents' }))
    expect(await screen.findByText('Documents')).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Back to chat' })).toBeOnTheScreen()

    // Back to Chat
    fireEvent.press(screen.getByRole('button', { name: 'Back to chat' }))
    expect(await screen.findByPlaceholderText('Ask Sakha')).toBeOnTheScreen()

    // Navigate to Connections
    fireEvent.press(screen.getByRole('button', { name: 'Open menu' }))
    fireEvent.press(await screen.findByRole('button', { name: 'Connections' }))
    expect(await screen.findByText('Connections')).toBeOnTheScreen()
    expect(screen.getByRole('button', { name: 'Back to chat' })).toBeOnTheScreen()

    // Back to Chat
    fireEvent.press(screen.getByRole('button', { name: 'Back to chat' }))
    expect(await screen.findByPlaceholderText('Ask Sakha')).toBeOnTheScreen()
  })

  it('swaps Live button to Send arrow when text is entered in composer', async () => {
    const session = fakeSession(signedIn)
    render(<Home session={session} />)

    // Empty text: Live button shown, Send not shown
    expect(await screen.findByRole('button', { name: 'Live' })).toBeOnTheScreen()
    expect(screen.queryByRole('button', { name: 'Send' })).toBeNull()

    // Enter text: Live swapped to Send
    fireEvent.changeText(screen.getByLabelText('Message'), 'Hello Sakha')
    expect(screen.getByRole('button', { name: 'Send' })).toBeOnTheScreen()
    expect(screen.queryByRole('button', { name: 'Live' })).toBeNull()

    // Clear text: Send swapped back to Live
    fireEvent.changeText(screen.getByLabelText('Message'), '')
    expect(screen.getByRole('button', { name: 'Live' })).toBeOnTheScreen()
    expect(screen.queryByRole('button', { name: 'Send' })).toBeNull()
  })

  it('keeps one Talk socket for the whole conversation, however often the chat reloads', async () => {
    LiveSocket.all = []
    const talk = jest.fn(
      async (events: TalkEvents) =>
        new TalkVoice(
          {
            url: 'ws://test/v1/voice/talk',
            timezone: 'Asia/Kathmandu',
            open: (url) => new LiveSocket(url) as unknown as WebSocket,
            againMs: [],
          },
          events,
        ),
    )
    const session = fakeSession(signedIn, {
      talk,
      talkAudio: (path: string) => ({ uri: `https://api.test${path}`, headers: {} }),
    })
    // The conversation grows by one exchange each time a turn is stored, as the server's does.
    const said: ReturnType<typeof message>[] = []
    jest.mocked(session.conversation).mockImplementation(async () => [...said])
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Live' }))
    expect(await screen.findByLabelText('Talk')).toBeOnTheScreen()
    await waitFor(() => expect(LiveSocket.all).toHaveLength(1))
    const socket = LiveSocket.all[0] as LiveSocket
    await act(async () => socket.accept())
    // Each stored turn reloads the conversation; Talk must stay on the same session.
    for (const reply of ['Ramro.', 'Ma pani.']) {
      said.push(message(`u${said.length}`, 'user', 'chat', 'Kasto chha?'))
      said.push(message(`a${said.length}`, 'assistant', 'chat:live', reply))
      await act(async () => socket.answer({ type: 'kept', said: 'Kasto chha?', reply }))
      expect(await screen.findByText(reply)).toBeOnTheScreen()
      await act(async () => socket.answer({ type: 'done' }))
    }
    await waitFor(() => expect(session.conversation).toHaveBeenCalled())
    expect(talk).toHaveBeenCalledTimes(1)
    expect(LiveSocket.all).toHaveLength(1)
  })

  it('toggles Live voice mode on tap and ends on ✕', async () => {
    const session = fakeSession(signedIn)
    render(<Home session={session} />)

    // Tap Live button
    fireEvent.press(await screen.findByRole('button', { name: 'Live' }))
    expect(await screen.findByLabelText('Live voice mode')).toBeOnTheScreen()

    // End Live voice mode
    fireEvent.press(screen.getByRole('button', { name: 'End voice mode' }))
    expect(await screen.findByPlaceholderText('Ask Sakha')).toBeOnTheScreen()
    expect(screen.queryByLabelText('Live voice mode')).toBeNull()
  })

  it('opens in Live by default and listens only after a tap; with Open in Live off it opens the chat', async () => {
    const recordSpy = jest.spyOn(listenModule, 'record')
    await devicePlatform.vault.set('open_in_live', 'false')

    const session = fakeSession(signedIn)
    const { unmount } = render(<Home session={session} />)

    // With Open in Live off: chat opens and recorder is NEVER called
    expect(await screen.findByPlaceholderText('Ask Sakha')).toBeOnTheScreen()
    expect(screen.queryByLabelText('Live voice mode')).toBeNull()
    expect(recordSpy).not.toHaveBeenCalled()

    unmount()
    recordSpy.mockClear()

    // By default the app opens in Live voice mode (A-93), and the microphone waits for a tap:
    // nothing in the room is heard before the person asks.
    await devicePlatform.vault.remove('open_in_live')
    render(<Home session={session} />)

    expect(await screen.findByLabelText('Live voice mode')).toBeOnTheScreen()
    expect(recordSpy).not.toHaveBeenCalled()
    fireEvent.press(screen.getByRole('button', { name: 'Start talking' }))
    await waitFor(() => {
      expect(recordSpy).toHaveBeenCalled()
    })

    recordSpy.mockRestore()
    await devicePlatform.vault.remove('open_in_live')
  })

  it('listens again once a Live reply has been said, and sends how long its stages took', async () => {
    type OnClip = Parameters<typeof listenModule.record>[1]
    let onClip: OnClip | null = null
    const recordSpy = jest.spyOn(listenModule, 'record').mockImplementation(async (_l, clip) => {
      onClip = clip
      return { finish: () => {}, cancel: () => {}, settle: () => {} }
    })
    type Said = { onDone?: () => void }
    const speakSpy = jest.requireMock<{ speak: jest.Mock<void, [string, Said?]> }>(
      'expo-speech',
    ).speak
    speakSpy.mockClear()
    const timings = jest.fn()
    const session = fakeSession(signedIn, {
      words: jest.fn(async () => ({ transcript: 'What first?', language: 'english' })),
      timings,
    })
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Live' }))
    await waitFor(() => expect(recordSpy).toHaveBeenCalledTimes(1))
    await act(async () => {
      onClip?.({
        heardSpeech: true,
        file: { uri: 'file:///c.ogg', name: 'c.ogg', type: 'audio/ogg' },
      } as never)
    })
    await waitFor(() => expect(speakSpy).toHaveBeenCalled())
    expect(speakSpy.mock.calls[0]?.[0]).toContain('Pay rent first.')
    expect(recordSpy).toHaveBeenCalledTimes(1) // never while Sakha speaks
    await act(async () => speakSpy.mock.calls[0]?.[1]?.onDone?.())
    await waitFor(() => expect(recordSpy).toHaveBeenCalledTimes(2))
    expect(timings).toHaveBeenCalledTimes(1)
    recordSpy.mockRestore()
  })

  it('in Live, a turn said over a reply still being written is sent, and the one it replaced ends quietly', async () => {
    type OnClip = Parameters<typeof listenModule.record>[1]
    let onClip: OnClip | null = null
    const recordSpy = jest.spyOn(listenModule, 'record').mockImplementation(async (_l, clip) => {
      onClip = clip
      return { finish: () => {}, cancel: () => {}, settle: () => {} }
    })
    let words = ['What first?', 'No, tomorrow']
    const session = fakeSession(signedIn, {
      words: jest.fn(async () => ({ transcript: words.shift() ?? '', language: 'english' })),
    })
    const quick = session.say
    let late: (() => void) | null = null
    session.say = jest.fn((said: string, show: (chunk: string) => void, ...rest: never[]) => {
      if (said !== 'What first?') return quick(said, show, ...rest)
      show('Pay rent first. Then ') // a sentence is said while the rest is still written
      return new Promise((_done, fail) => {
        late = () => fail(new Error('the stream was cut off'))
      })
    }) as typeof session.say
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Live' }))
    await waitFor(() => expect(recordSpy).toHaveBeenCalledTimes(1))
    await act(async () => {
      onClip?.({
        heardSpeech: true,
        file: { uri: 'file:///a.ogg', name: 'a.ogg', type: 'audio/ogg' },
      } as never)
    })
    fireEvent.press(await screen.findByRole('button', { name: 'Stop' }))
    await waitFor(() => expect(recordSpy).toHaveBeenCalledTimes(2))
    await act(async () => {
      onClip?.({
        heardSpeech: true,
        file: { uri: 'file:///b.ogg', name: 'b.ogg', type: 'audio/ogg' },
      } as never)
    })
    await waitFor(() => expect(session.say).toHaveBeenCalledTimes(2))
    expect((session.say as jest.Mock).mock.calls[1]?.[0]).toBe('No, tomorrow')
    await act(async () => late?.())
    expect(screen.queryByText('the stream was cut off')).toBeNull()
    expect(screen.queryByDisplayValue('What first?')).toBeNull()
    words = []
    recordSpy.mockRestore()
  })

  it('in Live, a reply talked over is told to the server as heard up to the word being said', async () => {
    type OnClip = Parameters<typeof listenModule.record>[1]
    let onClip: OnClip | null = null
    const recordSpy = jest.spyOn(listenModule, 'record').mockImplementation(async (_l, clip) => {
      onClip = clip
      return { finish: () => {}, cancel: () => {}, settle: () => {} }
    })
    const session = fakeSession(signedIn, {
      words: jest.fn(async () => ({ transcript: 'What first?', language: 'english' })),
      heard: jest.fn(async (_saidId: string, _said: string) => {}),
    })
    const quick = session.say
    const reply = '**Pay** rent first. Then call Sita.'
    session.say = jest.fn(async (said: string, show: (chunk: string) => void, ...rest: never[]) => {
      const turn = await quick(said, () => {}, ...rest)
      show(reply)
      return turn ? { ...turn, reply } : turn
    }) as typeof session.say
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Live' }))
    await waitFor(() => expect(recordSpy).toHaveBeenCalledTimes(1))
    await act(async () => {
      onClip?.({
        heardSpeech: true,
        file: { uri: 'file:///a.ogg', name: 'a.ogg', type: 'audio/ogg' },
      } as never)
    })
    fireEvent.press(await screen.findByRole('button', { name: 'Stop' }))
    // The device voice was on the first word; the reply is told as read aloud, without markup.
    const saidId = (session.say as jest.Mock).mock.calls[0]?.[2]
    await waitFor(() => expect(session.heard).toHaveBeenCalledWith(saidId, 'Pay'))
    recordSpy.mockRestore()
  })

  it('in Live with the socket on, streams what is said, takes the turn over it, and times it as the socket turn', async () => {
    micStreams().length = 0
    const live = liveVoice()
    type Speech = { speak: jest.Mock<void, [string, { onDone?: () => void }?]> }
    const speakSpy = jest.requireMock<Speech>('expo-speech').speak
    speakSpy.mockClear()
    const posted: unknown[] = []
    const api = {
      POST: async (_path: string, init: { body: unknown }) => {
        posted.push(init.body)
        return {}
      },
    }
    const words = jest.fn(async () => ({ transcript: 'unused', language: 'english' }))
    const session = fakeSession(signedIn, {
      live: async () => live,
      words,
      timings: (clock) => clock.send(api as never),
    })
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Live' }))
    await waitFor(() => expect(micStreams()).toHaveLength(1))
    const socket = LiveSocket.all[0] as LiveSocket
    act(() => socket.accept())
    act(() => micStreams()[0]?.push({ data: speech(3201).data, sampleRate: 16_000, channels: 1 }))
    await act(() => new Promise<void>((done) => setTimeout(done, 100)))
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() =>
      expect(socket.messages().at(-1)).toEqual({ type: 'end', frames: 2, turn: true }),
    )
    const id = socket.messages().find((m) => m.type === 'start')?.id
    act(() => {
      socket.answer({ type: 'words', id, text: 'What first?', language: null })
      socket.answer({ type: 'text', add: 'Call the landlord first.' })
      socket.answer({
        type: 'done',
        turn: {
          reply: 'Call the landlord first.',
          disclosure: null,
          crisis: false,
          held: false,
          citations: [],
          approvals: [],
        },
      })
    })
    await waitFor(() => expect(speakSpy).toHaveBeenCalled())
    expect(speakSpy.mock.calls[0]?.[0]).toContain('Call the landlord first.')
    expect(session.say).not.toHaveBeenCalled()
    await act(async () => speakSpy.mock.calls[0]?.[1]?.onDone?.())
    await waitFor(() => expect(posted).toHaveLength(1))
    expect(posted[0]).toMatchObject({ platform: 'android', transport: 'socket' })
    expect(words).not.toHaveBeenCalled()
    live.close()
  })

  /** Live with the socket on and a question card open: the words come back alone. */
  async function liveWithACardOpen() {
    micStreams().length = 0
    const live = liveVoice()
    const posted: unknown[] = []
    const api = {
      POST: async (_path: string, init: { body: unknown }) => {
        posted.push(init.body)
        return {}
      },
    }
    const session = fakeSession(signedIn, {
      live: async () => live,
      words: jest.fn(async () => ({ transcript: 'unused', language: 'english' })),
      timings: (clock) => clock.send(api as never),
    })
    session.ask()
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Live' }))
    expect(await screen.findByText('Which meeting should I move?')).toBeOnTheScreen()
    await waitFor(() => expect(micStreams()).toHaveLength(1))
    const socket = LiveSocket.all[0] as LiveSocket
    act(() => socket.accept())
    act(() => micStreams()[0]?.push({ data: speech(3201).data, sampleRate: 16_000, channels: 1 }))
    await act(() => new Promise<void>((done) => setTimeout(done, 100)))
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    // With a card open the words may be a choice, so the server does not start a turn on them.
    await waitFor(() =>
      expect(socket.messages().at(-1)).toEqual({ type: 'end', frames: 2, turn: false }),
    )
    const id = socket.messages().find((m) => m.type === 'start')?.id as string
    return { live, session, socket, id, posted }
  }

  it('in Live, a choice said on an open question lights its option and answers the card, not the chat', async () => {
    const { live, session, socket, id, posted } = await liveWithACardOpen()
    act(() => socket.answer({ type: 'words', id, text: 'the first one', language: null }))
    await waitFor(() =>
      expect(screen.getByRole('radio', { name: 'The dentist on Tuesday' })).toBeChecked(),
    )
    expect(session.answer).not.toHaveBeenCalled()
    await waitFor(
      () =>
        expect(session.answer).toHaveBeenCalledWith('q1', ['The dentist on Tuesday'], null, false),
      { timeout: 3000 },
    )
    expect(await screen.findByText('Done: The dentist on Tuesday.')).toBeOnTheScreen()
    expect(session.say).not.toHaveBeenCalled()
    expect(socket.messages().some((m) => m.type === 'say')).toBe(false)
    await waitFor(() => expect(posted).toHaveLength(1))
    live.close()
  })

  it('in Live with a question open, words that choose nothing take their turn over the socket', async () => {
    const { live, session, socket, id } = await liveWithACardOpen()
    act(() =>
      socket.answer({ type: 'words', id, text: 'Move the dentist to Friday', language: null }),
    )
    await waitFor(() =>
      expect(socket.messages().at(-1)).toEqual({
        type: 'say',
        id,
        text: 'Move the dentist to Friday',
      }),
    )
    expect(session.answer).not.toHaveBeenCalled()
    expect(screen.getByRole('radio', { name: 'The dentist on Tuesday' })).not.toBeChecked()
    live.close()
  })

  it('in Live, a socket lost before the words sends the kept audio as a clip and times the turn as the clip', async () => {
    micStreams().length = 0
    let opened = 0
    const live = liveVoice((url) => {
      opened += 1
      if (opened > 1) throw new Error('no connection')
      return new LiveSocket(url) as unknown as WebSocket
    })
    type Speech = { speak: jest.Mock<void, [string, { onDone?: () => void }?]> }
    const speakSpy = jest.requireMock<Speech>('expo-speech').speak
    speakSpy.mockClear()
    const posted: unknown[] = []
    const api = {
      POST: async (_path: string, init: { body: unknown }) => {
        posted.push(init.body)
        return {}
      },
    }
    const words = jest.fn(async (_file: DeviceFile) => ({
      transcript: 'What first?',
      language: 'english',
    }))
    const session = fakeSession(signedIn, {
      live: async () => live,
      words,
      timings: (clock) => clock.send(api as never),
    })
    render(<Home session={session} />)
    fireEvent.press(await screen.findByRole('button', { name: 'Live' }))
    await waitFor(() => expect(micStreams()).toHaveLength(1))
    const socket = LiveSocket.all[0] as LiveSocket
    act(() => socket.accept())
    act(() => micStreams()[0]?.push({ data: speech(3201).data, sampleRate: 16_000, channels: 1 }))
    await act(() => new Promise<void>((done) => setTimeout(done, 100)))
    fireEvent.press(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(socket.messages().at(-1)?.type).toBe('end'))
    const started = socket.messages().find((m) => m.type === 'start')?.id
    expect(started).toEqual(expect.any(String))
    act(() => socket.drop(1006))
    await waitFor(() => expect(words).toHaveBeenCalledTimes(1))
    expect(words.mock.calls[0]?.[0]).toMatchObject({ name: 'voice.wav', type: 'audio/wav' })
    expect((await words.mock.calls[0]?.[0].bytes?.())?.byteLength).toBe(44 + 6400)
    await waitFor(() => expect(speakSpy).toHaveBeenCalled())
    // The server may have started this turn from `end`: the same id is answered once.
    expect(session.say).toHaveBeenCalledWith('What first?', expect.any(Function), started, true)
    await act(async () => speakSpy.mock.calls[0]?.[1]?.onDone?.())
    await waitFor(() => expect(posted).toHaveLength(1))
    expect(posted[0]).toMatchObject({ platform: 'android', transport: 'clip' })
    live.close()
  })

  it('changes the chat ground when palette is chosen in Settings and keeps it after restart', async () => {
    const saved: Record<string, string> = {
      'pa-sakha-palette': 'classic',
      open_in_live: 'false',
    }
    const store = {
      get: jest.fn((k: string) => Promise.resolve(saved[k] ?? null)),
      set: jest.fn((k: string, v: string) => {
        saved[k] = v
        return Promise.resolve()
      }),
      remove: jest.fn((k: string) => {
        delete saved[k]
        return Promise.resolve()
      }),
    }

    const session = fakeSession(signedIn)
    const { unmount } = render(
      <ThemeProvider store={store}>
        <Home session={session} initialScreen="settings" />
      </ThemeProvider>,
    )

    // Verify Settings opened and choose Dusk palette
    expect(await screen.findByRole('header', { name: 'Settings' })).toBeOnTheScreen()
    fireEvent.press(await screen.findByRole('radio', { name: 'Dusk' }))
    expect(saved['pa-sakha-palette']).toBe('dusk')

    // Restart app with the same store
    unmount()
    render(
      <ThemeProvider store={store}>
        <Home session={session} />
      </ThemeProvider>,
    )

    expect(await screen.findByPlaceholderText('Ask Sakha')).toBeOnTheScreen()
    expect(saved['pa-sakha-palette']).toBe('dusk')
  })
})
