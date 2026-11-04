import {
  type DeviceFile,
  DUMP_QUIET_MS,
  DUMPING_AFTER_MS,
  type Schemas,
  SETTLED_MS,
} from '@pa-sakha/ts-core'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react-native'
import * as ExpoAudio from 'expo-audio'
import * as Speech from 'expo-speech'
import { createRef } from 'react'
import { Home, type Inbox, type SessionLike } from './Home'
import type { Incoming } from './incoming'
import { HOLD_MS } from './voice/Hold'
import { EARLY_MS, LONGEST_MS, METER_INTERVAL_MS, NO_SPEECH_MS, SILENCE_MS } from './voice/listen'
import { pickDeviceVoice } from './voice/speak'
import { LiveSocket, liveVoice, micStreams, speech } from './voice/testing'
import { CHOICE_SHOWN_MS, CHOICE_TAPPED_MS, VoiceHome, type VoiceSession } from './voice/VoiceHome'
import { MIN_LEVEL_INTERVAL_MS, Wave, type WaveHandle } from './voice/Wave'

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
            names: { fact_id: 'Asha, sister' }, // by argument, as the server sends them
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
    words: jest.fn(async () => ({
      transcript: 'What should I do first?',
      language: 'english',
    })),
    heard: jest.fn(async (_saidId: string, _said: string) => {}),
    ...overrides,
  }
}

describe('VoiceHome on Android', () => {
  beforeEach(() => {
    jest.clearAllMocks()
  })

  it('shows the first-run microphone prompt when permission is not yet granted, then listens on allow', async () => {
    jest
      .mocked(ExpoAudio.getRecordingPermissionsAsync)
      .mockResolvedValueOnce({ granted: false, status: 'undetermined' } as never)
    const session = makeVoiceSession()
    render(<VoiceHome session={session} onOpen={() => {}} />)

    await waitFor(() => {
      expect(screen.getByText('Talk to Sakha right away')).toBeTruthy()
      expect(screen.getByTestId('voice-state')).toHaveTextContent('Tap to talk')
    })
    expect(ExpoAudio.requestRecordingPermissionsAsync).not.toHaveBeenCalled()

    fireEvent.press(screen.getByLabelText('Allow microphone'))
    await waitFor(() => {
      expect(ExpoAudio.requestRecordingPermissionsAsync).toHaveBeenCalledTimes(1)
      expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening')
    })
  })

  it('starts listening on arrival when microphone permission is already granted, speaks via local device voice only, and supports barge-in', async () => {
    const session = makeVoiceSession()
    render(<VoiceHome session={session} onOpen={() => {}} />)

    await waitFor(() => {
      expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening')
    })

    fireEvent.press(screen.getByLabelText('Done speaking'))

    await waitFor(() => {
      expect(session.words).toHaveBeenCalledTimes(1)
      expect(session.say).toHaveBeenCalledWith(
        'What should I do first?',
        expect.any(Function),
        expect.any(String),
        true,
      )
      expect(screen.getByTestId('voice-transcript')).toHaveTextContent('What should I do first?')
      expect(screen.getByTestId('voice-reply')).toHaveTextContent(
        'Start with the first thing on your list.',
      )
      expect(screen.getByTestId('voice-state')).toHaveTextContent('Speaking')
    })

    // Must use the local voice (`en-us-x-sfg-local`), never the network voice (`en-us-x-sfg-network`).
    expect(Speech.speak).toHaveBeenCalledWith(
      expect.stringContaining('Start with the first thing on your list.'),
      expect.objectContaining({
        voice: 'en-us-x-sfg-local',
        language: 'en-US',
      }),
    )

    // Barge-in: tapping the flame while Sakha speaks stops TTS and starts listening immediately.
    fireEvent.press(screen.getByLabelText('Stop and talk'))
    await waitFor(() => {
      expect(Speech.stop).toHaveBeenCalled()
      expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening')
    })
    // The server is told the person heard only the first word, under the message's own id.
    const saidId = jest.mocked(session.say).mock.calls[0]?.[2]
    await waitFor(() => expect(session.heard).toHaveBeenCalledWith(saidId, 'Start'))
  })

  it('lights the chosen card for 800 ms on a spoken choice, 240 ms on a tapped choice, and requires a 600 ms hold for approvals', async () => {
    jest.useFakeTimers()
    try {
      let nextSpoken = 'पहिलो'
      const session = makeVoiceSession({
        words: jest.fn(async () => ({ transcript: nextSpoken, language: 'nepali' })),
      })

      render(<VoiceHome session={session} onOpen={() => {}} />)
      await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))

      // Open keyboard and type "Move my meeting" to bring up a QuestionCard.
      fireEvent.press(screen.getByLabelText('Type instead'))
      fireEvent.changeText(screen.getByLabelText('Type to Sakha'), 'Move my meeting')
      fireEvent.press(screen.getByLabelText('Send'))

      await waitFor(() => {
        expect(screen.getByLabelText('Question: Which meeting')).toBeTruthy()
        expect(screen.getByLabelText('1 The dentist on Tuesday')).toBeTruthy()
      })

      // Speak "पहिलो" ("the first one"): lights the card for 800 ms before sending.
      fireEvent.press(screen.getByLabelText('Stop and talk'))
      await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
      fireEvent.press(screen.getByLabelText('Done speaking'))

      await waitFor(() => {
        expect(screen.getByLabelText('1 The dentist on Tuesday').props.accessibilityState).toEqual({
          selected: true,
        })
      })
      // Not sent before 800 ms:
      expect(session.answer).not.toHaveBeenCalled()
      await act(async () => {
        jest.advanceTimersByTime(CHOICE_SHOWN_MS)
      })
      await waitFor(() => {
        expect(session.answer).toHaveBeenCalledWith('q1', ['The dentist on Tuesday'], null, false)
        expect(screen.getByTestId('voice-reply')).toHaveTextContent('Done: The dentist on Tuesday.')
      })
      // With a card open only `words` was called, never `voice`.
      expect(session.voice).not.toHaveBeenCalled()

      // Bring up the QuestionCard again and tap option 2: sends after 240 ms (`CHOICE_TAPPED_MS`).
      fireEvent.changeText(screen.getByLabelText('Type to Sakha'), 'Move my meeting')
      fireEvent.press(screen.getByLabelText('Send'))
      await waitFor(() => expect(screen.getByLabelText('2 The review with Prakash')).toBeTruthy())

      fireEvent.press(screen.getByLabelText('2 The review with Prakash'))
      expect(session.answer).toHaveBeenCalledTimes(1)
      await act(async () => {
        jest.advanceTimersByTime(CHOICE_TAPPED_MS)
      })
      await waitFor(() => {
        expect(session.answer).toHaveBeenLastCalledWith(
          'q1',
          ['The review with Prakash'],
          null,
          false,
        )
      })

      // Trigger an ApprovalCard ("Forget Asha") and speak "हुन्छ" ("yes").
      fireEvent.changeText(screen.getByLabelText('Type to Sakha'), 'Forget Asha')
      fireEvent.press(screen.getByLabelText('Send'))

      await waitFor(() => {
        expect(screen.getByText('This needs your OK')).toBeTruthy()
        expect(screen.getByText('Forget fact about Asha.')).toBeTruthy()
        // The fact in words, under a label a person reads, never its id.
        expect(screen.getByText('Fact')).toBeTruthy()
        expect(screen.getByText('Asha, sister')).toBeTruthy()
        expect(screen.queryByText('f1')).toBeNull()
      })

      nextSpoken = 'हुन्छ'
      fireEvent.press(screen.getByLabelText('Stop and talk'))
      await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
      fireEvent.press(screen.getByLabelText('Done speaking'))

      await waitFor(() => {
        expect(screen.getByTestId('voice-reply')).toHaveTextContent('Hold the button to approve.')
      })
      // Must not have decided the approval by voice!
      expect(session.decide).not.toHaveBeenCalled()

      // A quick tap (release before HOLD_MS) must not approve!
      const holdBtn = screen.getByLabelText('Approve (hold)')
      fireEvent(holdBtn, 'pressIn')
      await act(async () => {
        jest.advanceTimersByTime(200)
      })
      fireEvent(holdBtn, 'pressOut')
      await act(async () => {
        jest.advanceTimersByTime(HOLD_MS)
      })
      expect(session.decide).not.toHaveBeenCalled()

      // Holding for HOLD_MS (600 ms) approves the action.
      fireEvent(holdBtn, 'pressIn')
      await act(async () => {
        jest.advanceTimersByTime(HOLD_MS + 20)
      })
      await waitFor(() => {
        expect(session.decide).toHaveBeenCalledWith('ap1', true)
        expect(screen.getByTestId('voice-reply')).toHaveTextContent('Done.')
      })
    } finally {
      jest.useRealTimers()
    }
  })

  it('never sends a clip when no speech was heard before NO_SPEECH_MS, and auto-stops after SILENCE_MS of silence', async () => {
    jest.useFakeTimers()
    const Ctor = ExpoAudio.AudioModule.AudioRecorder as unknown as {
      setMockMetering: (db: number) => void
    }
    try {
      Ctor.setMockMetering(-60) // silence

      const session = makeVoiceSession()
      render(<VoiceHome session={session} onOpen={() => {}} />)
      await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))

      // Advance past NO_SPEECH_MS (8000 ms) of silence:
      await act(async () => {
        jest.advanceTimersByTime(NO_SPEECH_MS + 200)
      })
      await waitFor(() => {
        expect(screen.getByTestId('voice-state')).toHaveTextContent(
          'I did not hear anything. Tap to try again.',
        )
      })
      expect(session.words).not.toHaveBeenCalled()

      // Now tap to try again, speak for 300 ms, then go silent for SILENCE_MS (1200 ms):
      Ctor.setMockMetering(-10) // loud speech
      fireEvent.press(screen.getByLabelText('Try again'))
      await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))

      await act(async () => {
        jest.advanceTimersByTime(300)
      })
      Ctor.setMockMetering(-60) // silence after speech
      await act(async () => {
        jest.advanceTimersByTime(SILENCE_MS + 200)
      })

      await waitFor(() => {
        expect(session.words).toHaveBeenCalledTimes(1)
        expect(screen.getByTestId('voice-transcript')).toHaveTextContent('What should I do first?')
      })
      expect(LONGEST_MS).toBe(55_000)
    } finally {
      Ctor.setMockMetering(-10)
      jest.useRealTimers()
    }
  })

  it('waits out a pause in a long dump, and ends it on the longer quiet', async () => {
    jest.useFakeTimers()
    const Ctor = ExpoAudio.AudioModule.AudioRecorder as unknown as {
      setMockMetering: (db: number) => void
    }
    try {
      Ctor.setMockMetering(-10) // talking
      const session = makeVoiceSession()
      render(<VoiceHome session={session} onOpen={() => {}} />)
      await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
      await act(async () => {
        jest.advanceTimersByTime(DUMPING_AFTER_MS + 1000)
      })
      // A pause past the usual wait is a breath in a dump, not its end.
      Ctor.setMockMetering(-60)
      await act(async () => {
        jest.advanceTimersByTime(SILENCE_MS + 400)
      })
      expect(session.words).not.toHaveBeenCalled()
      await act(async () => {
        jest.advanceTimersByTime(DUMP_QUIET_MS - SILENCE_MS)
      })
      await waitFor(() => expect(session.words).toHaveBeenCalledTimes(1))
    } finally {
      Ctor.setMockMetering(-10)
      jest.useRealTimers()
    }
  })

  it('uses early words from first pause so words route is called once (A28)', async () => {
    jest.useFakeTimers()
    const Ctor = ExpoAudio.AudioModule.AudioRecorder as unknown as {
      setMockMetering: (db: number) => void
    }
    try {
      Ctor.setMockMetering(-10) // loud speech
      const session = makeVoiceSession()
      render(<VoiceHome session={session} onOpen={() => {}} />)
      await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))

      // Speak for 300 ms:
      await act(async () => {
        jest.advanceTimersByTime(300)
      })
      expect(session.words).not.toHaveBeenCalled()

      // Pause begins (silence: -60 dB)
      Ctor.setMockMetering(-60)

      // Advance by EARLY_MS (400 ms) + 20 ms:
      await act(async () => {
        jest.advanceTimersByTime(EARLY_MS + 20)
      })

      // Early words were asked for at 400 ms pause:
      expect(session.words).toHaveBeenCalledTimes(1)

      // Remaining silence completes (total SILENCE_MS = 1200 ms, so 800 ms more):
      await act(async () => {
        jest.advanceTimersByTime(SILENCE_MS - EARLY_MS + 100)
      })

      // Words route was NOT called a second time; early words stood:
      await waitFor(() => {
        expect(session.words).toHaveBeenCalledTimes(1)
        expect(screen.getByTestId('voice-transcript')).toHaveTextContent('What should I do first?')
      })
    } finally {
      Ctor.setMockMetering(-10)
      jest.useRealTimers()
    }
  })

  it('discards early words and re-queries words route if user speaks again after first pause (A28)', async () => {
    jest.useFakeTimers()
    const Ctor = ExpoAudio.AudioModule.AudioRecorder as unknown as {
      setMockMetering: (db: number) => void
    }
    try {
      Ctor.setMockMetering(-10) // first speech
      const session = makeVoiceSession()
      render(<VoiceHome session={session} onOpen={() => {}} />)
      await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))

      // Speak for 300 ms:
      await act(async () => {
        jest.advanceTimersByTime(300)
      })

      // Pause for EARLY_MS + 50 ms:
      Ctor.setMockMetering(-60)
      await act(async () => {
        jest.advanceTimersByTime(EARLY_MS + 50)
      })
      expect(session.words).toHaveBeenCalledTimes(1)

      // User resumes speaking!
      Ctor.setMockMetering(-10)
      await act(async () => {
        jest.advanceTimersByTime(400)
      })

      // Final silence:
      Ctor.setMockMetering(-60)
      await act(async () => {
        jest.advanceTimersByTime(SILENCE_MS + 200)
      })

      // Words route was called again because additional speech invalidated the early clip:
      await waitFor(() => {
        expect(session.words).toHaveBeenCalledTimes(2)
        expect(screen.getByTestId('voice-transcript')).toHaveTextContent('What should I do first?')
      })
    } finally {
      Ctor.setMockMetering(-10)
      jest.useRealTimers()
    }
  })

  it('words that end a sentence end the clip before SILENCE_MS (A28 settling)', async () => {
    jest.useFakeTimers()
    const Ctor = ExpoAudio.AudioModule.AudioRecorder as unknown as {
      setMockMetering: (db: number) => void
    }
    try {
      Ctor.setMockMetering(-10)
      const session = makeVoiceSession({
        words: jest.fn(async () => ({
          transcript: 'Remind me to call Sita tomorrow at 10.',
          language: 'english',
        })),
      })
      render(<VoiceHome session={session} onOpen={() => {}} />)
      await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))

      // Speak for 300 ms:
      await act(async () => {
        jest.advanceTimersByTime(300)
      })

      // Pause begins (-60 dB)
      Ctor.setMockMetering(-60)

      // Reach EARLY_MS (400 ms) + 20 ms: early words requested
      await act(async () => {
        jest.advanceTimersByTime(EARLY_MS + 20)
      })
      expect(session.words).toHaveBeenCalledTimes(1)

      // Allow words promise to resolve and settle recording
      await act(async () => {
        await Promise.resolve()
      })

      // Advance to SETTLED_MS (600 ms from quiet start): quiet is now 620 ms >= SETTLED_MS
      // but well under SILENCE_MS (1200 ms)
      await act(async () => {
        jest.advanceTimersByTime(SETTLED_MS - EARLY_MS + 20)
      })

      // Clip ended early without waiting out the full 1200 ms:
      await waitFor(() => {
        expect(screen.getByTestId('voice-transcript')).toHaveTextContent(
          'Remind me to call Sita tomorrow at 10.',
        )
      })
    } finally {
      Ctor.setMockMetering(-10)
      jest.useRealTimers()
    }
  })

  it('words that end on and or ani wait out the full SILENCE_MS (A28 settling)', async () => {
    jest.useFakeTimers()
    const Ctor = ExpoAudio.AudioModule.AudioRecorder as unknown as {
      setMockMetering: (db: number) => void
    }
    try {
      Ctor.setMockMetering(-10)
      const session = makeVoiceSession({
        words: jest.fn(async () => ({
          transcript: 'Call Sita and',
          language: 'english',
        })),
      })
      render(<VoiceHome session={session} onOpen={() => {}} />)
      await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))

      // Speak for 300 ms:
      await act(async () => {
        jest.advanceTimersByTime(300)
      })

      // Pause begins (-60 dB)
      Ctor.setMockMetering(-60)

      // Reach EARLY_MS (400 ms) + 20 ms: early words requested
      await act(async () => {
        jest.advanceTimersByTime(EARLY_MS + 20)
      })
      expect(session.words).toHaveBeenCalledTimes(1)

      await act(async () => {
        await Promise.resolve()
      })

      // Advance past SETTLED_MS (e.g. 700 ms of quiet):
      await act(async () => {
        jest.advanceTimersByTime(SETTLED_MS - EARLY_MS + 80)
      })

      // Because "and" leads on, the clip does NOT end at SETTLED_MS; transcript not yet set:
      expect(screen.queryByTestId('voice-transcript')).toBeNull()

      // Complete remaining silence up to SILENCE_MS (1200 ms):
      await act(async () => {
        jest.advanceTimersByTime(SILENCE_MS - SETTLED_MS + 100)
      })

      // Now it ends after full SILENCE_MS:
      await waitFor(() => {
        expect(screen.getByTestId('voice-transcript')).toHaveTextContent('Call Sita and')
      })
    } finally {
      Ctor.setMockMetering(-10)
      jest.useRealTimers()
    }
  })

  it('filters out network voices in pickDeviceVoice', () => {
    const voices: Speech.Voice[] = [
      {
        identifier: 'en-us-x-sfg-network',
        name: 'Network Voice',
        quality: Speech.VoiceQuality.Default,
        language: 'en-US',
      },
      {
        identifier: 'ne-np-x-nep-network',
        name: 'Nepali Network',
        quality: Speech.VoiceQuality.Default,
        language: 'ne-NP',
      },
    ]
    expect(pickDeviceVoice(voices, 'en-US')).toBeNull()
    expect(pickDeviceVoice(voices, 'ne-NP')).toBeNull()
  })

  it('opens the voice home by default, navigates to other screens, and returns listening via the lamp button or assistant intent', async () => {
    let pendingIncoming: Incoming | null = null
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
      searchKnowledge: async () => [],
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

    // 1. App opens in Live voice mode with the mic OFF until a tap (A-93); ending it leaves the
    // chat home with the composer ready
    expect(await screen.findByLabelText('Live voice mode')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Tap to talk' })).toBeTruthy()
    fireEvent.press(screen.getByRole('button', { name: 'End voice mode' }))
    expect(await screen.findByPlaceholderText('Ask Sakha')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Live' })).toBeTruthy()

    // 2. Open drawer and navigate to Today, then back to Chat
    fireEvent.press(screen.getByRole('button', { name: 'Open menu' }))
    expect(await screen.findByPlaceholderText('Search knowledge...')).toBeTruthy()
    fireEvent.press(screen.getByRole('button', { name: 'Today' }))
    expect(await screen.findByRole('header', { name: 'Today' })).toBeTruthy()
    fireEvent.press(screen.getByRole('button', { name: 'Back to chat' }))
    expect(await screen.findByPlaceholderText('Ask Sakha')).toBeTruthy()

    // 3. Open drawer and navigate to Knowledge, then back to Chat
    fireEvent.press(screen.getByRole('button', { name: 'Open menu' }))
    fireEvent.press(screen.getByRole('button', { name: 'Knowledge' }))
    expect(await screen.findByText('What Sakha knows')).toBeTruthy()
    fireEvent.press(screen.getByRole('button', { name: 'Back to chat' }))

    // 4. Tap Live button to enter Live voice mode, then end with ✕
    fireEvent.press(screen.getByRole('button', { name: 'Live' }))
    expect(await screen.findByLabelText('Live voice mode')).toBeTruthy()
    fireEvent.press(screen.getByRole('button', { name: 'End voice mode' }))
    expect(await screen.findByPlaceholderText('Ask Sakha')).toBeTruthy()

    // 5. Trigger an incoming assistant intent `{ listen: true }`
    act(() => {
      pendingIncoming = { listen: true }
      notifyArrival?.()
    })
    expect(await screen.findByLabelText('Live voice mode')).toBeTruthy()
  })

  it('renders Wave four-harmonic curve and enforces the 30 Hz level update cap', () => {
    expect(MIN_LEVEL_INTERVAL_MS).toBeGreaterThanOrEqual(33)
    expect(METER_INTERVAL_MS).toBeGreaterThanOrEqual(34)

    const ref = createRef<WaveHandle>()
    const onPress = jest.fn()
    render(<Wave ref={ref} state="listening" label="Done speaking" onPress={onPress} />)
    expect(screen.getByTestId('wave-canvas')).toBeTruthy()
    ref.current?.level(0.6)
    ref.current?.beat()
    fireEvent.press(screen.getByLabelText('Done speaking'))
    expect(onPress).toHaveBeenCalledTimes(1)
  })

  it('speaks a streamed reply sentence by sentence while the rest is being written', async () => {
    const session = makeVoiceSession({
      say: jest.fn(async (_text: string, show?: (written: string) => void) => {
        show?.('Call Sita first. ')
        show?.('Call Sita first. Then the dentist at eleven; that is all.')
        return makeTurn('Call Sita first. Then the dentist at eleven; that is all.')
      }),
    })
    render(<VoiceHome session={session} onOpen={() => {}} />)

    await waitFor(() => {
      expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening')
    })

    fireEvent.press(screen.getByLabelText('Done speaking'))

    await waitFor(() => {
      expect(screen.getByTestId('voice-reply')).toHaveTextContent(
        'Call Sita first. Then the dentist at eleven; that is all.',
      )
    })
    expect(Speech.speak).toHaveBeenCalledWith(
      expect.stringContaining('Call Sita first.'),
      expect.anything(),
    )
  })

  it('cancels the first microphone start if a second start arrives while starting', async () => {
    let resolveFirstRecord!: () => void
    const firstStarted = new Promise<void>((resolve) => {
      resolveFirstRecord = resolve
    })

    let callCount = 0
    jest.mocked(ExpoAudio.setAudioModeAsync).mockImplementation(async () => {
      callCount++
      if (callCount === 1) {
        await firstStarted
      }
    })

    try {
      const session = makeVoiceSession()
      render(<VoiceHome session={session} onOpen={() => {}} />)

      // First start is in flight waiting on firstStarted.
      // Trigger a second start while the first is pending.
      fireEvent.press(screen.getByLabelText('Talk to Sakha'))

      // Now let the first start complete.
      resolveFirstRecord()

      await waitFor(() => {
        expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening')
      })
    } finally {
      jest.mocked(ExpoAudio.setAudioModeAsync).mockImplementation(async () => {})
    }
  })
})

describe('VoiceHome over the live voice socket', () => {
  const wait = (ms: number) => act(() => new Promise<void>((done) => setTimeout(done, ms)))
  const id = () => String(LiveSocket.all[0]?.messages().find((m) => m.type === 'start')?.id)

  beforeEach(() => {
    jest.clearAllMocks()
    micStreams().length = 0
  })

  it('with the socket off, records a clip and sends it as before', async () => {
    const session = makeVoiceSession({ live: async () => null })
    render(<VoiceHome session={session} onOpen={() => {}} />)
    await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
    fireEvent.press(screen.getByLabelText('Done speaking'))
    await waitFor(() =>
      expect(screen.getByTestId('voice-reply')).toHaveTextContent(
        'Start with the first thing on your list.',
      ),
    )
    expect(session.words).toHaveBeenCalledWith(
      expect.objectContaining({ uri: 'file:///cache/voice.ogg', type: 'audio/ogg' }),
    )
    expect(micStreams()).toHaveLength(0)
  })

  it('streams the microphone as 16 kHz frames, ends the utterance, and shows the reply the socket turn gives', async () => {
    const live = liveVoice()
    const session = makeVoiceSession({ live: async () => live })
    render(<VoiceHome session={session} onOpen={() => {}} />)
    await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
    const mic = micStreams()[0]
    expect(mic?.mockOptions).toEqual({ sampleRate: 16000, channels: 1, encoding: 'int16' })
    const socket = LiveSocket.all[0] as LiveSocket
    act(() => socket.accept())

    // The phone gave 48 kHz instead of the 16 kHz asked for: 200 ms of it is two frames.
    const { data } = speech(9603)
    act(() => mic?.push({ data, sampleRate: 48_000, channels: 1 }))
    await wait(100) // the level is read every 40 ms: speech was heard
    fireEvent.press(screen.getByLabelText('Done speaking'))

    await waitFor(() =>
      expect(socket.messages().at(-1)).toEqual({ type: 'end', frames: 2, turn: true }),
    )
    expect(socket.messages().slice(0, 2)).toEqual([
      { type: 'hello', timezone: 'Asia/Kathmandu' },
      { type: 'start', id: id() },
    ])
    expect(socket.frames().map((f) => [f.frame, f.pcm.byteLength])).toEqual([
      [0, 3200],
      [1, 3200],
    ])

    act(() => {
      socket.answer({ type: 'words', id: id(), text: 'What should I do first?', language: null })
      socket.answer({ type: 'text', add: 'Start with ' })
      socket.answer({ type: 'done', turn: makeTurn('Start with the report.') })
    })
    await waitFor(() =>
      expect(screen.getByTestId('voice-reply')).toHaveTextContent('Start with the report.'),
    )
    expect(screen.getByTestId('voice-transcript')).toHaveTextContent('What should I do first?')
    expect(session.say).not.toHaveBeenCalled()
    expect(session.words).not.toHaveBeenCalled()
    live.close()
  })

  it('sends the kept frames as a WAV clip when the socket drops before the words and cannot be had again', async () => {
    let opened = 0
    const live = liveVoice((url) => {
      opened += 1
      if (opened > 1) throw new Error('no connection')
      return new LiveSocket(url) as unknown as WebSocket
    })
    const words = jest.fn(async (_file: DeviceFile) => ({
      transcript: 'What should I do first?',
      language: 'english',
    }))
    const session = makeVoiceSession({ live: async () => live, words })
    render(<VoiceHome session={session} onOpen={() => {}} />)
    await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
    const socket = LiveSocket.all[0] as LiveSocket
    act(() => socket.accept())

    const { samples, data } = speech(3201) // 16 kHz: two whole frames
    act(() => micStreams()[0]?.push({ data, sampleRate: 16_000, channels: 1 }))
    await wait(100)
    fireEvent.press(screen.getByLabelText('Done speaking'))
    await waitFor(() => expect(socket.messages().at(-1)?.type).toBe('end'))
    const started = socket.messages().find((m) => m.type === 'start')?.id
    expect(started).toEqual(expect.any(String))
    act(() => socket.drop(1006))

    await waitFor(() => expect(words).toHaveBeenCalledTimes(1))
    const clip = words.mock.calls[0]?.[0] as DeviceFile
    expect(clip).toMatchObject({ name: 'voice.wav', type: 'audio/wav' })
    const bytes = (await clip.bytes?.()) as Uint8Array
    expect(bytes.byteLength).toBe(44 + 6400)
    const heard = new DataView(bytes.buffer, bytes.byteOffset + 44)
    expect(Array.from({ length: 3200 }, (_, i) => heard.getInt16(i * 2, true))).toEqual(
      samples.slice(0, 3200),
    )
    await waitFor(() =>
      expect(screen.getByTestId('voice-reply')).toHaveTextContent(
        'Start with the first thing on your list.',
      ),
    )
    // The server may have started this turn from `end`: the same id is answered once.
    expect(session.say).toHaveBeenCalledWith(
      'What should I do first?',
      expect.any(Function),
      started,
      true,
    )
    live.close()
  })

  it('streams a dump past the 55 s of a clip, a stretch heard at a pause once it is 20 s long', async () => {
    jest.useFakeTimers()
    try {
      const live = liveVoice()
      const session = makeVoiceSession({ live: async () => live })
      render(<VoiceHome session={session} onOpen={() => {}} />)
      await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
      const socket = LiveSocket.all[0] as LiveSocket
      act(() => socket.accept())
      await act(async () => {
        jest.advanceTimersByTime(200)
      })
      const loud = speech(1600).data
      const quiet = new ArrayBuffer(3200)
      const talk = async (ms: number, data: ArrayBuffer) => {
        for (let t = 0; t < ms; t += 100) {
          act(() => micStreams()[0]?.push({ data, sampleRate: 16_000, channels: 1 }))
          await act(async () => {
            jest.advanceTimersByTime(100)
          })
        }
      }
      const peeks = () => socket.messages().filter((m) => m.type === 'peek')
      await talk(10_000, loud)
      await talk(EARLY_MS + 200, quiet) // a breath 10 s in, before the dump: early words
      expect(peeks()).toHaveLength(1)
      await talk(15_000, loud)
      await talk(EARLY_MS + 200, quiet) // a breath in the dump, 25 s since the start: a cut
      expect(peeks()).toHaveLength(2)
      expect(Number(peeks()[1]?.frames)).toBeGreaterThanOrEqual(250)
      await talk(5_000, loud)
      await talk(EARLY_MS + 200, quiet) // 5 s after the cut: nothing asked for
      expect(peeks()).toHaveLength(2)
      await talk(LONGEST_MS - 25_000, loud)
      expect(socket.messages().some((m) => m.type === 'end')).toBe(false)
      await talk(DUMP_QUIET_MS + 400, quiet)
      expect(socket.messages().at(-1)).toEqual({
        type: 'end',
        frames: socket.frames().length,
        turn: true,
      })
      live.close()
    } finally {
      jest.useRealTimers()
    }
  })

  it('sends a dump longer than one clip as clips in order when the socket cannot be had again', async () => {
    let opened = 0
    const live = liveVoice((url) => {
      opened += 1
      if (opened > 1) throw new Error('no connection')
      return new LiveSocket(url) as unknown as WebSocket
    })
    const sizes: number[] = []
    const words = jest.fn(async (file: DeviceFile) => {
      const bytes = (await file.bytes?.()) as Uint8Array
      sizes.push(bytes.byteLength)
      return { transcript: `part ${sizes.length}`, language: 'english' }
    })
    const session = makeVoiceSession({ live: async () => live, words })
    render(<VoiceHome session={session} onOpen={() => {}} />)
    await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
    const socket = LiveSocket.all[0] as LiveSocket
    act(() => socket.accept())
    // 70 s of speech in one buffer: 700 frames, more than one clip may hold.
    act(() =>
      micStreams()[0]?.push({ data: speech(1_120_001).data, sampleRate: 16_000, channels: 1 }),
    )
    await wait(100)
    fireEvent.press(screen.getByLabelText('Done speaking'))
    await waitFor(() => expect(socket.messages().at(-1)?.type).toBe('end'))
    act(() => socket.drop(1006))

    await waitFor(() => expect(words).toHaveBeenCalledTimes(2))
    // Every frame once, the first clip cut in its last 10 s at its quietest frame.
    const [first = 0, second = 0] = sizes.map((size) => (size - 44) / 3200)
    expect(first + second).toBe(700)
    expect(first).toBeGreaterThan(400)
    expect(first).toBeLessThanOrEqual(500)
    await waitFor(() =>
      expect(session.say).toHaveBeenCalledWith(
        'part 1 part 2',
        expect.any(Function),
        expect.any(String),
        true,
      ),
    )
    live.close()
  })

  it('with a card open, ends the utterance for its words only and answers the card', async () => {
    const live = liveVoice()
    const session = makeVoiceSession({ live: async () => live })
    jest.mocked(session.questions).mockResolvedValue([
      {
        id: 'q1',
        header: 'Which meeting',
        question: 'Which meeting should I move?',
        options: ['The dentist on Tuesday', 'The review with Prakash'],
        multi: false,
        tainted: false,
        expires_at: '2026-10-04T00:00:00Z',
      },
    ])
    render(<VoiceHome session={session} onOpen={() => {}} />)
    await waitFor(() => expect(screen.getByText('Which meeting should I move?')).toBeTruthy())
    await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
    const socket = LiveSocket.all[0] as LiveSocket
    act(() => socket.accept())
    act(() => micStreams()[0]?.push({ data: speech(1601).data, sampleRate: 16_000, channels: 1 }))
    await wait(100)
    fireEvent.press(screen.getByLabelText('Done speaking'))
    await waitFor(() =>
      expect(socket.messages().at(-1)).toEqual({ type: 'end', frames: 1, turn: false }),
    )
    act(() => socket.answer({ type: 'words', id: id(), text: 'the second one', language: null }))
    await waitFor(() =>
      expect(session.answer).toHaveBeenCalledWith('q1', ['The review with Prakash'], null, false),
    )
    expect(socket.messages().some((m) => m.type === 'say')).toBe(false)
    live.close()
  })
})

describe('VoiceHome barge-in (A-96)', () => {
  const wait = (ms: number) => act(() => new Promise<void>((done) => setTimeout(done, ms)))

  beforeEach(() => {
    jest.clearAllMocks()
    micStreams().length = 0
  })

  async function speaking(session: VoiceSession) {
    render(<VoiceHome session={session} onOpen={() => {}} />)
    await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
    fireEvent.press(screen.getByLabelText('Done speaking'))
    await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Speaking'))
  }

  it('with it on, talking over Sakha through the echo-cancelled source stops it and listens', async () => {
    const session = makeVoiceSession({ live: async () => null, bargeIn: async () => true })
    await speaking(session)
    await waitFor(() => expect(micStreams()).toHaveLength(1))
    const mic = micStreams()[0]
    expect(mic?.mockOptions).toEqual({
      sampleRate: 16000,
      channels: 1,
      encoding: 'int16',
      audioSource: 'voice_communication',
    })
    expect(Speech.stop).not.toHaveBeenCalled()

    act(() => mic?.push({ data: speech(1600).data, sampleRate: 16_000, channels: 1 }))
    await wait(400) // past BARGE_MS of speech
    await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
    expect(Speech.stop).toHaveBeenCalled()
    // The watcher let go of the microphone before listening took it.
    expect((mic as unknown as { stop: jest.Mock }).stop).toHaveBeenCalled()
  })

  it('over the live socket, what was said over Sakha starts the next utterance', async () => {
    const live = liveVoice()
    const session = makeVoiceSession({ live: async () => live, bargeIn: async () => true })
    render(<VoiceHome session={session} onOpen={() => {}} />)
    await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
    const socket = LiveSocket.all[0] as LiveSocket
    act(() => socket.accept())
    act(() => micStreams()[0]?.push({ data: speech(3201).data, sampleRate: 16_000, channels: 1 }))
    await wait(100)
    fireEvent.press(screen.getByLabelText('Done speaking'))
    await waitFor(() => expect(socket.messages().at(-1)?.type).toBe('end'))
    const first = String(socket.messages().find((m) => m.type === 'start')?.id)
    act(() => {
      socket.answer({ type: 'words', id: first, text: 'What should I do first?', language: null })
      socket.answer({ type: 'done', turn: makeTurn('Start with the report.') })
    })
    await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Speaking'))

    await waitFor(() => expect(micStreams()).toHaveLength(2))
    const over = speech(1601)
    act(() => micStreams()[1]?.push({ data: over.data, sampleRate: 16_000, channels: 1 }))
    await wait(400)
    await waitFor(() => expect(screen.getByTestId('voice-state')).toHaveTextContent('Listening'))
    // The watcher's microphone is the listen's: not closed and opened again, so what is said
    // while listening starts is kept.
    act(() => micStreams()[1]?.push({ data: speech(3201).data, sampleRate: 16_000, channels: 1 }))
    await wait(100)
    expect(micStreams()).toHaveLength(2)

    const starts = socket.sent.flatMap((m, i) => ('type' in m && m.type === 'start' ? [i] : []))
    expect(starts).toHaveLength(2)
    const next = socket.sent.slice((starts[1] as number) + 1).filter((m) => 'frame' in m)
    expect(next.length).toBeGreaterThanOrEqual(3) // what was said over Sakha, then after
    const lead = next[0] as { frame: number; pcm: Uint8Array }
    expect(lead.frame).toBe(0)
    expect(Array.from(lead.pcm)).toEqual(Array.from(new Uint8Array(over.data, 0, 3200)))
    live.close()
  })

  it('a moment of sound shorter than BARGE_MS leaves Sakha speaking', async () => {
    const session = makeVoiceSession({ live: async () => null, bargeIn: async () => true })
    await speaking(session)
    await waitFor(() => expect(micStreams()).toHaveLength(1))
    const mic = micStreams()[0]
    act(() => mic?.push({ data: speech(1600).data, sampleRate: 16_000, channels: 1 }))
    await wait(120)
    act(() => mic?.push({ data: new ArrayBuffer(3200), sampleRate: 16_000, channels: 1 }))
    await wait(400)
    expect(screen.getByTestId('voice-state')).toHaveTextContent('Speaking')
    expect(Speech.stop).not.toHaveBeenCalled()
  })

  it('with it off, the microphone stays closed while Sakha speaks', async () => {
    const session = makeVoiceSession({ live: async () => null, bargeIn: async () => false })
    await speaking(session)
    await wait(200)
    expect(micStreams()).toHaveLength(0)
  })
})
