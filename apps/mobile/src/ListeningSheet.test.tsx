import type { Schemas } from '@pa-sakha/ts-core'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native'
import * as ExpoAudio from 'expo-audio'
import * as Speech from 'expo-speech'
import { Home, type Inbox, type SessionLike } from './Home'
import type { Incoming } from './incoming'
import { ListeningSheet, type VoiceSession } from './ListeningSheet'

function makeTurn(reply: string, overrides: Partial<Schemas['TurnOut']> = {}): Schemas['TurnOut'] {
  return {
    reply,
    citations: [],
    approvals: [],
    disclosure: null,
    crisis: false,
    held: false,
    ...overrides,
  }
}

function makeVoiceSession(overrides: Partial<VoiceSession> = {}): VoiceSession {
  let questions: Schemas['QuestionCard'][] = []
  let approvals: Schemas['ActionCard'][] = []
  return {
    approvals: jest.fn(async () => approvals),
    questions: jest.fn(async () => questions),
    decide: jest.fn(async () => {
      approvals = []
      return 'executed'
    }),
    answer: jest.fn(async (_id, chosen) => {
      questions = []
      return makeTurn(`Done: ${chosen[0] ?? ''}.`)
    }),
    say: jest.fn(async (text: string) => {
      if (text.includes('Move my meeting')) {
        questions = [
          {
            id: 'q1',
            header: 'Which meeting',
            question: 'Which meeting should I move?',
            options: ['The dentist on Tuesday', 'The review with Prakash'],
            multi: false,
            tainted: false,
            expires_at: '2026-10-04T00:00:00Z',
          },
        ]
        return makeTurn('Which meeting should I move?')
      }
      if (text.includes('Forget Asha')) {
        approvals = [
          {
            id: 'ap1',
            tool: 'forget_fact',
            args: { fact_id: 'f1' },
            provenance: { fact_id: 'user' },
            names: { fact_id: 'Asha, sister' },
            reason: 'Forget fact about Asha',
            tainted: false,
            expires_at: '2026-10-04T00:00:00Z',
          },
        ]
        return makeTurn('I asked for your approval.', { approvals })
      }
      return makeTurn('Start with the first thing on your list.')
    }),
    voice: jest.fn(async () => ({
      transcript: 'What should I do first?',
      language: 'english',
      turn: makeTurn('Start with the first thing on your list.'),
    })),
    ...overrides,
  }
}

describe('ListeningSheet on Android', () => {
  beforeEach(() => {
    jest.clearAllMocks()
  })

  it('never asks RECORD_AUDIO permission until the sheet is opened', async () => {
    const session = makeVoiceSession()
    render(<ListeningSheet open={false} onClose={() => {}} session={session} />)
    expect(ExpoAudio.requestRecordingPermissionsAsync).not.toHaveBeenCalled()
  })

  it('transitions from listening to thinking to speaking, and speaks the reply', async () => {
    const session = makeVoiceSession()
    render(<ListeningSheet open={true} onClose={() => {}} session={session} />)

    await waitFor(() => {
      expect(ExpoAudio.requestRecordingPermissionsAsync).toHaveBeenCalledTimes(1)
      expect(screen.getByText('Listening')).toBeTruthy()
    })

    fireEvent.press(screen.getByLabelText('Done speaking'))

    await waitFor(() => {
      expect(session.voice).toHaveBeenCalledTimes(1)
      expect(screen.getByText(/What should I do first\?/)).toBeTruthy()
      expect(screen.getByText(/Start with the first thing on your list\./)).toBeTruthy()
      expect(screen.getByText('Speaking')).toBeTruthy()
    })
    expect(Speech.speak).toHaveBeenCalledWith(
      expect.stringContaining('Start with the first thing on your list.'),
      expect.objectContaining({ language: 'en-US' }),
    )

    fireEvent.press(screen.getByLabelText('Stop speaking'))
    await waitFor(() => {
      expect(Speech.stop).toHaveBeenCalled()
      expect(screen.getByText('Ready')).toBeTruthy()
    })
  })

  it('answers a question card by voice in Nepali and never approves an action by voice alone', async () => {
    let nextSpoken = 'पहिलो'
    const session = makeVoiceSession({
      voice: jest.fn(async () => ({
        transcript: nextSpoken,
        language: 'nepali',
        turn: makeTurn('Heard.'),
      })),
      words: jest.fn(async () => ({ transcript: nextSpoken, language: 'nepali' })),
    })

    render(<ListeningSheet open={true} onClose={() => {}} session={session} />)

    await waitFor(() => expect(screen.getByText('Listening')).toBeTruthy())

    // Type "Move my meeting" in the sheet to bring up a QuestionCard.
    fireEvent.changeText(screen.getByLabelText('Type to Sakha'), 'Move my meeting')
    fireEvent.press(screen.getByLabelText('Send'))

    await waitFor(() => {
      expect(screen.getByText('Which meeting should I move?')).toBeTruthy()
      expect(screen.getByLabelText('The dentist on Tuesday')).toBeTruthy()
    })

    // Speak "पहिलो" ("the first one"): answers the question automatically.
    fireEvent.press(screen.getByLabelText('Listen again'))
    await waitFor(() => expect(screen.getByText('Listening')).toBeTruthy())
    fireEvent.press(screen.getByLabelText('Done speaking'))

    await waitFor(() => {
      expect(session.answer).toHaveBeenCalledWith('q1', ['The dentist on Tuesday'], null, false)
      expect(screen.getByText(/Done: The dentist on Tuesday\./)).toBeTruthy()
    })

    // Trigger an ApprovalCard ("Forget Asha") and speak "हुन्छ" ("yes").
    fireEvent.changeText(screen.getByLabelText('Type to Sakha'), 'Forget Asha')
    fireEvent.press(screen.getByLabelText('Send'))

    await waitFor(() => {
      expect(screen.getByText('Approve: forget fact')).toBeTruthy()
    })

    nextSpoken = 'हुन्छ'
    fireEvent.press(screen.getByLabelText('Listen again'))
    await waitFor(() => expect(screen.getByText('Listening')).toBeTruthy())
    fireEvent.press(screen.getByLabelText('Done speaking'))

    await waitFor(() => {
      expect(screen.getByText('Tap Approve to confirm this action.')).toBeTruthy()
    })
    // Must not have decided the approval by voice!
    expect(session.decide).not.toHaveBeenCalled()
    // With a card open only the words were heard: no spoken choice became a chat turn.
    expect(session.voice).not.toHaveBeenCalled()
    expect(session.words).toHaveBeenCalledTimes(2)

    // Physical press on Approve decides it.
    fireEvent.press(screen.getByLabelText('Approve forget fact'))
    await waitFor(() => {
      expect(session.decide).toHaveBeenCalledWith('ap1', true)
      expect(screen.getByText('Done.')).toBeTruthy()
    })
  })

  it('shows a clear message and stays in Ready state when microphone permission is denied', async () => {
    jest
      .mocked(ExpoAudio.requestRecordingPermissionsAsync)
      .mockResolvedValueOnce({ granted: false, status: 'denied' } as never)
    const session = makeVoiceSession()
    render(<ListeningSheet open={true} onClose={() => {}} session={session} />)

    await waitFor(() => {
      expect(screen.getByText('Microphone permission was denied. Type below instead.')).toBeTruthy()
      expect(screen.getByText('Ready')).toBeTruthy()
    })
  })

  it('opens the listening sheet from the Talk button on every screen or from an assistant incoming intent', async () => {
    let pendingIncoming: Incoming | null = { listen: true }
    let notifyArrival: (() => void) | null = null
    const inbox: Inbox = {
      take: () => {
        const next = pendingIncoming
        pendingIncoming = null
        return next
      },
      listen: (cb) => {
        notifyArrival = cb
        return () => {}
      },
    }
    const voiceSession = makeVoiceSession()
    const fullSession: SessionLike = {
      ...voiceSession,
      restore: async () => ({ signedIn: true, adult: true }),
      signIn: async () => ({ signedIn: true, adult: true }),
      confirmAdult: async () => ({ signedIn: true, adult: true }),
      signOut: async () => ({ signedIn: false, adult: false }),
      deleteAccount: async () => ({ signedIn: false, adult: false }),
      onSignedOut: null,
      interview: async () => ({ done: true, questions: [] }),
      onboard: async () => ({
        crisis: false,
        facts: 0,
        first_plan: 'r1',
        message: 'Ready.',
      }),
      today: async () => ({ rituals: [], items: [], events: [] }),
      act: async () => {},
      accept: async () => {},
      capture: async () => null,
      flush: async () => ({ waiting: 0, refused: [] }),
      settle: async (d) => d,
      forget: async () => ({ items: 0, facts: 0, facts_kept: 0, people: 0 }),
      settings: async () => null,
      pick: async () => null,
      keep: async () => ({
        id: 'd1',
        pages: 1,
        status: 'extracted',
        hidden_chars: 0,
        queued: false,
        event_id: null,
      }),
      keepLink: async () => ({
        id: 'd2',
        pages: 1,
        status: 'extracted',
        hidden_chars: 0,
        queued: false,
        event_id: null,
      }),
      documents: async () => [],
      deleteDocument: async () => {},
      shareDownload: async () => {},
      inbox: async () => ({ questions: [], approvals: [], to_confirm: [] }),
      later: async () => 'evening',
      conversation: async () => [],
      reportReply: async () => 'r1',
      withdrawReplyReport: async () => {},
      debugSharing: async () => ({
        sharing_until: null,
        captures: 0,
        reads: [],
        reports: [],
        report_reads: [],
      }),
      knowledge: async () => ({ groups: [], to_confirm: [] }),
      factsIn: async () => [],
      episodes: async () => [],
      correctEpisode: async () => {},
      deleteEpisode: async () => {},
      coverage: async () => [],
      pages: async () => [],
      audit: async () => [],
      why: async () => ({
        fact: {} as Schemas['FactView'],
        sources: [],
        history: [],
      }),
      correct: async () => {},
      confirm: async () => {},
      deleteFact: async () => {},
      saveSettings: async (s) => s,
      connectCalendar: async () => {},
      calendarStatus: async () => null,
      disconnectCalendar: async () => {},
      securityLog: async () => ({ rotations: [] }),
      shareForDebugging: async () => ({
        sharing_until: null,
        captures: 0,
        reads: [],
        reports: [],
        report_reads: [],
      }),
      stopDebugSharing: async () => ({
        sharing_until: null,
        captures: 0,
        reads: [],
        reports: [],
        report_reads: [],
      }),
    }

    render(<Home session={fullSession} inbox={inbox} />)

    // Because `pendingIncoming` had `{ listen: true }`, the listening sheet opens automatically once Today is ready!
    await waitFor(() => {
      expect(screen.getByLabelText('Close voice sheet')).toBeTruthy()
    })

    // Close it, then open it via the Talk button in the tab bar.
    fireEvent.press(screen.getByLabelText('Close voice sheet'))
    await waitFor(() => {
      expect(screen.queryByLabelText('Close voice sheet')).toBeNull()
    })

    fireEvent.press(screen.getByLabelText('Talk to Sakha'))
    await waitFor(() => {
      expect(screen.getByLabelText('Close voice sheet')).toBeTruthy()
    })

    // Also test a late arrival via `notifyArrival`.
    fireEvent.press(screen.getByLabelText('Close voice sheet'))
    await waitFor(() => {
      expect(screen.queryByLabelText('Close voice sheet')).toBeNull()
    })
    act(() => {
      pendingIncoming = { listen: true }
      notifyArrival?.()
    })
    await waitFor(() => {
      expect(screen.getByLabelText('Close voice sheet')).toBeTruthy()
    })
  })
})
