import type { Schemas } from '@pa-sakha/ts-core'
import { act, fireEvent, render, screen } from '@testing-library/react-native'
import { Memory, type MemorySession } from './Memory'
import { ThemeProvider } from './theme'

describe('Memory summary on mobile', () => {
  let pages: Schemas['PageOut'][]
  let facts: Schemas['FactView'][]
  let deleteFactMock: jest.Mock

  beforeEach(() => {
    pages = []
    facts = []
    deleteFactMock = jest.fn().mockImplementation(async (id: string) => {
      facts = facts.filter((f) => f.id !== id)
      pages = pages.map((p) => {
        if (p.path !== 'core.md') return p
        const rawLines = p.markdown.split('\n')
        const keepLines: string[] = []
        const keepIds: (string | null)[] = []
        for (let i = 0; i < rawLines.length; i++) {
          if (p.line_ids?.[i] !== id) {
            keepLines.push(rawLines[i] ?? '')
            keepIds.push(p.line_ids?.[i] ?? null)
          }
        }
        return {
          ...p,
          markdown: keepLines.join('\n'),
          line_ids: keepIds,
        }
      })
    })
  })

  const makeSession = (): MemorySession => ({
    knowledge: jest.fn().mockImplementation(async () => ({
      groups: [{ domain: 'general', facts, total: facts.length }],
      to_confirm: [],
    })),
    factsIn: jest.fn().mockResolvedValue([]),
    searchKnowledge: jest.fn().mockResolvedValue([]),
    episodes: jest.fn().mockResolvedValue([]),
    correctEpisode: jest.fn().mockResolvedValue(true),
    deleteEpisode: jest.fn().mockResolvedValue(undefined),
    why: jest.fn().mockResolvedValue(null),
    correct: jest.fn().mockResolvedValue(undefined),
    confirm: jest.fn().mockResolvedValue(undefined),
    deleteFact: deleteFactMock,
    audit: jest.fn().mockResolvedValue([]),
    pages: jest.fn().mockImplementation(async () => pages),
    coverage: jest.fn().mockResolvedValue([]),
    shareDownload: jest.fn().mockResolvedValue(undefined),
  })

  const renderMemory = async (session: MemorySession) => {
    const rendered = render(
      <ThemeProvider>
        <Memory session={session} />
      </ThemeProvider>,
    )
    // Wait for initial loads to resolve
    await act(async () => {})
    return rendered
  }

  it('renders the empty state when no facts exist', async () => {
    pages = []
    await renderMemory(makeSession())
    expect(
      screen.getByText(
        'Sakha has nothing about you yet. Tell it about your day, or add a document.',
      ),
    ).toBeTruthy()
  })

  it('shows a line whose fact is not loaded as text, with nothing to open or forget', async () => {
    pages = [
      {
        path: 'core.md',
        version: 1,
        compiled_at: '2026-11-03T10:00:00Z',
        markdown: '# About you\n\n## Health\n- takes: insulin\n',
        cites: ['f9'],
        line_ids: [null, null, null, 'f9'],
      },
    ]
    await renderMemory(makeSession())
    expect(screen.getByText('takes: insulin')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'takes: insulin' })).toBeNull()
  })

  it('renders a summary with three lines in order', async () => {
    pages = [
      {
        path: 'core.md',
        version: 1,
        compiled_at: '2026-11-03T10:00:00Z',
        markdown:
          '# About you\n\n## Who you are\n- lives in: Pokhara\n- job: Teacher\n\n## Goals\n- finish: thesis\n',
        cites: ['f1', 'f2', 'f3'],
        line_ids: [null, null, null, 'f1', 'f2', null, null, 'f3'],
      },
    ]
    facts = [
      {
        id: 'f1',
        subject: 'me',
        predicate: 'lives in',
        value: 'Pokhara',
        domain: 'general',
        status: 'active',
        sensitivity: 'low',
        confidence: 1,
        attribution: 'you',
        kind: 'biographical',
        object: null,
        recorded_at: '2026-11-03T10:00:00Z',
        sources: [],
        trust: 'user_direct',
        valid_from: null,
        valid_to: null,
      },
      {
        id: 'f2',
        subject: 'me',
        predicate: 'job',
        value: 'Teacher',
        domain: 'general',
        status: 'active',
        sensitivity: 'low',
        confidence: 1,
        attribution: 'you',
        kind: 'biographical',
        object: null,
        recorded_at: '2026-11-03T10:00:00Z',
        sources: [],
        trust: 'user_direct',
        valid_from: null,
        valid_to: null,
      },
      {
        id: 'f3',
        subject: 'me',
        predicate: 'finish',
        value: 'thesis',
        domain: 'general',
        status: 'active',
        sensitivity: 'low',
        confidence: 1,
        attribution: 'you',
        kind: 'goal_context',
        object: null,
        recorded_at: '2026-11-03T10:00:00Z',
        sources: [],
        trust: 'user_direct',
        valid_from: null,
        valid_to: null,
      },
    ]

    await renderMemory(makeSession())
    expect(screen.getByText('Who you are')).toBeTruthy()
    expect(screen.getByText('lives in: Pokhara')).toBeTruthy()
    expect(screen.getByText('job: Teacher')).toBeTruthy()
    expect(screen.getByText('Goals')).toBeTruthy()
    expect(screen.getByText('finish: thesis')).toBeTruthy()
  })

  it('opens a fact row and reloads when forgotten', async () => {
    pages = [
      {
        path: 'core.md',
        version: 1,
        compiled_at: '2026-11-03T10:00:00Z',
        markdown: '# About you\n\n## Who you are\n- lives in: Pokhara\n- job: Teacher\n',
        cites: ['f1', 'f2'],
        line_ids: [null, null, null, 'f1', 'f2'],
      },
    ]
    facts = [
      {
        id: 'f1',
        subject: 'me',
        predicate: 'lives in',
        value: 'Pokhara',
        domain: 'general',
        status: 'active',
        sensitivity: 'low',
        confidence: 1,
        attribution: 'you',
        kind: 'biographical',
        object: null,
        recorded_at: '2026-11-03T10:00:00Z',
        sources: [],
        trust: 'user_direct',
        valid_from: null,
        valid_to: null,
      },
    ]

    await renderMemory(makeSession())
    const rowButton = screen.getByLabelText('lives in: Pokhara')
    expect(rowButton).toBeTruthy()

    // Tap to expand
    await act(async () => {
      fireEvent.press(rowButton)
    })

    // Find and press Delete button in summary
    const deleteButton = screen.getAllByLabelText('Delete me lives in')[0]
    if (!deleteButton) throw new Error('Delete button missing')
    expect(deleteButton).toBeTruthy()

    await act(async () => {
      fireEvent.press(deleteButton)
    })

    expect(deleteFactMock).toHaveBeenCalledWith('f1')

    // After reload, line should no longer be present
    expect(screen.queryByLabelText('lives in: Pokhara')).toBeNull()
    // job: Teacher is not among the loaded facts: it stays as text with nothing to open.
    expect(screen.getByText('job: Teacher')).toBeTruthy()
    expect(screen.queryByLabelText('job: Teacher')).toBeNull()
  })
})
